"""Behaviour contracts for same-session parallel turn lanes (full-conditions §1).

The engine in ``gateway/parallel_lanes.py`` must guarantee: bounded
concurrency, shared-but-isolated context snapshots, per-resource write
serialization, and transcript commits in submission order (user/assistant
pairs, so role alternation survives any completion order).
"""

from __future__ import annotations

import asyncio

import pytest

from gateway.config import GatewayConfig
from gateway.parallel_lanes import (
    CommittedTurn,
    ResourceLockRegistry,
    SessionLaneScheduler,
    resolve_parallel_turns,
)


def _collector():
    committed: list[CommittedTurn] = []

    async def commit(turn: CommittedTurn) -> None:
        committed.append(turn)

    return committed, commit


@pytest.mark.asyncio
async def test_lanes_run_concurrently_up_to_cap():
    committed, commit = _collector()
    scheduler = SessionLaneScheduler(max_lanes=2, commit=commit)
    started: list[int] = []
    both_started = asyncio.Event()
    release = asyncio.Event()

    async def body(ctx):
        started.append(ctx.seq)
        if len(started) == 2:
            both_started.set()
        await release.wait()
        return f"answer-{ctx.seq}"

    t0 = await scheduler.submit("q0", body)
    t1 = await scheduler.submit("q1", body)
    await asyncio.wait_for(both_started.wait(), timeout=5)
    # Both bodies are in flight at once — that is the concurrency contract.
    assert sorted(started) == [0, 1]
    release.set()
    await scheduler.aclose()
    assert [c.seq for c in committed] == [0, 1]
    assert [c.assistant_text for c in committed] == ["answer-0", "answer-1"]
    assert t0.done() and t1.done()


@pytest.mark.asyncio
async def test_commits_stay_in_submission_order_when_lane_finishes_out_of_order():
    committed, commit = _collector()
    scheduler = SessionLaneScheduler(max_lanes=2, commit=commit)
    gate_first = asyncio.Event()

    async def body(ctx):
        if ctx.seq == 0:
            await gate_first.wait()  # first submission finishes LAST
            return "slow"
        gate_first.set()
        return "fast"

    await scheduler.submit("q0", body)
    await scheduler.submit("q1", body)
    await scheduler.aclose()
    # The transcript order is submission order, never completion order.
    assert [(c.seq, c.assistant_text) for c in committed] == [(0, "slow"), (1, "fast")]


@pytest.mark.asyncio
async def test_lane_cap_defers_extra_turns():
    committed, commit = _collector()
    scheduler = SessionLaneScheduler(max_lanes=2, commit=commit)
    in_flight = 0
    peak = 0
    release = asyncio.Event()

    async def body(ctx):
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        await release.wait()
        in_flight -= 1
        return "ok"

    for i in range(4):
        await scheduler.submit(f"q{i}", body)
    await asyncio.sleep(0.1)
    assert peak == 2  # cap held while all four were submitted
    release.set()
    await scheduler.aclose()
    assert [c.seq for c in committed] == [0, 1, 2, 3]


@pytest.mark.asyncio
async def test_resource_locks_serialize_same_resource_only():
    registry = ResourceLockRegistry()
    order: list[str] = []
    first_inside = asyncio.Event()
    second_inside_other = asyncio.Event()

    async def worker(name: str, resource: str, gate: asyncio.Event):
        await registry.acquire(resource)
        try:
            order.append(f"{name}:enter")
            gate.set()
            await asyncio.sleep(0.05)
            order.append(f"{name}:exit")
        finally:
            registry.release(resource)

    t1 = asyncio.ensure_future(worker("a", "file:/x", first_inside))
    await first_inside.wait()
    t2 = asyncio.ensure_future(worker("b", "file:/x", asyncio.Event()))
    t3 = asyncio.ensure_future(worker("c", "file:/y", second_inside_other))
    await asyncio.wait_for(second_inside_other.wait(), timeout=5)
    # Same resource: b has NOT entered while a holds file:/x.
    assert "b:enter" not in order
    # Different resource: c entered concurrently.
    assert "c:enter" in order
    await asyncio.gather(t1, t2, t3)
    assert order.index("a:exit") < order.index("b:enter")


@pytest.mark.asyncio
async def test_snapshots_are_shared_in_content_but_isolated_in_identity():
    committed, commit = _collector()
    base_history = [{"role": "user", "content": "earlier"}]
    scheduler = SessionLaneScheduler(
        max_lanes=2, commit=commit, snapshot_provider=lambda: base_history
    )
    seen: list[list] = []

    async def body(ctx):
        ctx.history.append({"role": "user", "content": ctx.user_text})
        seen.append(ctx.history)
        return "ok"

    await scheduler.submit("one", body)
    await scheduler.submit("two", body)
    await scheduler.aclose()
    # Each lane saw the shared prefix plus only its own turn.
    assert all(len(h) == 2 for h in seen)
    assert {h[1]["content"] for h in seen} == {"one", "two"}
    # The provider's list was never mutated by a lane.
    assert base_history == [{"role": "user", "content": "earlier"}]


@pytest.mark.asyncio
async def test_cancelled_lane_still_commits_its_slot_and_unblocks_later_lanes():
    committed, commit = _collector()
    scheduler = SessionLaneScheduler(max_lanes=2, commit=commit)
    never = asyncio.Event()

    async def stuck(ctx):
        await never.wait()
        return "unreachable"

    async def quick(ctx):
        return "done"

    t0 = await scheduler.submit("q0", stuck)
    await scheduler.submit("q1", quick)
    await asyncio.sleep(0.05)
    t0.cancel()
    await scheduler.aclose()
    assert [c.seq for c in committed] == [0, 1]
    assert committed[0].assistant_text is None
    assert committed[0].error is not None
    assert committed[1].assistant_text == "done"


@pytest.mark.asyncio
async def test_failed_lane_commits_error_and_later_lanes_proceed():
    committed, commit = _collector()
    scheduler = SessionLaneScheduler(max_lanes=2, commit=commit)

    async def boom(ctx):
        raise ValueError("model exploded")

    async def fine(ctx):
        return "fine"

    await scheduler.submit("q0", boom)
    await scheduler.submit("q1", fine)
    await scheduler.aclose()
    assert committed[0].assistant_text is None
    assert isinstance(committed[0].error, ValueError)
    assert committed[1].assistant_text == "fine"


def test_resolve_parallel_turns_defaults_disabled():
    assert resolve_parallel_turns(None).enabled is False
    assert resolve_parallel_turns({}).enabled is False
    assert resolve_parallel_turns({"gateway": {"parallel_turns": "junk"}}).enabled is False


def test_resolve_parallel_turns_from_raw_mapping_and_config_object():
    raw = {"gateway": {"parallel_turns": {"enabled": True, "max_lanes": 3}}}
    cfg = resolve_parallel_turns(raw)
    assert cfg.enabled is True and cfg.max_lanes == 3

    gateway_config = GatewayConfig.from_dict(
        {"parallel_turns": {"enabled": True, "max_lanes": 99}}
    )
    cfg2 = resolve_parallel_turns(gateway_config)
    assert cfg2.enabled is True
    assert cfg2.max_lanes == 8  # clamped to the supported ceiling


def test_gateway_config_roundtrip_preserves_parallel_turns():
    config = GatewayConfig.from_dict({"parallel_turns": {"enabled": True, "max_lanes": 4}})
    restored = GatewayConfig.from_dict(config.to_dict())
    assert restored.parallel_turns_enabled is True
    assert restored.parallel_turns_max_lanes == 4
