"""Parallel turn lanes for a single gateway session (full-conditions §1).

The gateway historically runs one turn per session at a time: a message that
arrives while the agent is busy is queued and only runs after the current turn
fully drains. The user's requirement is different — messages sent in quick
succession to the SAME chat should run concurrently against the same session
context, without delegating to separate sessions/subagents.

This module is the scheduling engine for that behaviour. It owns the three
invariants that make same-session concurrency safe:

* **Lane cap.** At most ``max_lanes`` turn bodies execute at once per session;
  the rest wait in a FIFO intake queue.
* **Snapshot sharing.** Every lane receives a snapshot of the conversation
  history taken at dispatch time (a shallow copy — lanes never see each
  other's in-flight turns, and the system prompt / cached prefix is never
  rebuilt mid-conversation).
* **Ordered pair commit.** Turn results are committed to the transcript
  strictly in submission order, one (user, assistant) pair at a time, so role
  alternation in the shared history is preserved no matter which lane finishes
  first. A cancelled lane still occupies its commit slot (reported with
  ``assistant_text=None``) so later lanes are never blocked behind it.

Write-style side effects are serialized per resource through
:class:`ResourceLockRegistry`: two lanes may run at once, but their critical
sections for the same file/resource never overlap.

The engine is transport-agnostic: the caller supplies the turn body as an
async callable and the commit sink as an async callable. The gateway runner
consults :func:`resolve_parallel_turns` (config ``gateway.parallel_turns``)
to decide whether a session's queued follow-ups go through the lanes.
"""

from __future__ import annotations

import asyncio
import itertools
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence

__all__ = [
    "CommittedTurn",
    "LaneContext",
    "ParallelTurnsConfig",
    "ResourceLockRegistry",
    "SessionLaneScheduler",
    "resolve_parallel_turns",
]


@dataclass(frozen=True)
class ParallelTurnsConfig:
    """Resolved ``gateway.parallel_turns`` settings (raw gateway YAML)."""

    enabled: bool = False
    max_lanes: int = 2

    def clamped(self) -> "ParallelTurnsConfig":
        return ParallelTurnsConfig(
            enabled=bool(self.enabled),
            max_lanes=max(1, min(int(self.max_lanes or 2), 8)),
        )


def resolve_parallel_turns(config: Any) -> ParallelTurnsConfig:
    """Read parallel-turn settings from a GatewayConfig or a raw config mapping.

    The runner carries a :class:`gateway.config.GatewayConfig`; tests and
    tooling may pass the raw YAML mapping (``{"gateway": {"parallel_turns":
    {...}}}`` or the gateway section itself). Anything malformed falls back
    to disabled — the serial path stays the default and the failure mode.
    """
    try:
        if config is None:
            return ParallelTurnsConfig()
        if hasattr(config, "parallel_turns_enabled"):
            return ParallelTurnsConfig(
                enabled=bool(getattr(config, "parallel_turns_enabled", False)),
                max_lanes=int(getattr(config, "parallel_turns_max_lanes", 2) or 2),
            ).clamped()
        gateway_cfg = (config or {}).get("gateway") or {}
        raw = gateway_cfg.get("parallel_turns")
        if raw is None:
            raw = (config or {}).get("parallel_turns") or {}
        if not isinstance(raw, dict):
            return ParallelTurnsConfig()
        return ParallelTurnsConfig(
            enabled=bool(raw.get("enabled", False)),
            max_lanes=int(raw.get("max_lanes", 2)),
        ).clamped()
    except Exception:
        return ParallelTurnsConfig()


@dataclass(frozen=True)
class CommittedTurn:
    """One turn handed to the commit sink, in submission order."""

    seq: int
    user_text: str
    assistant_text: Optional[str]  # None when the lane was cancelled/failed
    error: Optional[BaseException] = None


@dataclass
class LaneContext:
    """What a lane's turn body receives."""

    seq: int
    lane_index: int
    user_text: str
    #: Conversation history snapshot taken at dispatch (shallow copy).
    history: List[Any]
    #: Shared per-resource write locks for this session.
    locks: "ResourceLockRegistry"


class ResourceLockRegistry:
    """Async locks keyed by resource name, with refcounted cleanup."""

    def __init__(self) -> None:
        self._locks: Dict[str, asyncio.Lock] = {}
        self._refs: Dict[str, int] = {}
        self._guard = asyncio.Lock()

    async def acquire(self, resource: str) -> None:
        async with self._guard:
            lock = self._locks.get(resource)
            if lock is None:
                lock = asyncio.Lock()
                self._locks[resource] = lock
                self._refs[resource] = 0
            self._refs[resource] += 1
        await lock.acquire()

    def release(self, resource: str) -> None:
        lock = self._locks.get(resource)
        if lock is None:
            return
        lock.release()
        self._refs[resource] -= 1
        if self._refs[resource] <= 0 and not lock.locked():
            self._locks.pop(resource, None)
            self._refs.pop(resource, None)

    def locked(self, resource: str) -> bool:
        lock = self._locks.get(resource)
        return bool(lock and lock.locked())


TurnBody = Callable[[LaneContext], Awaitable[str]]
CommitSink = Callable[[CommittedTurn], Awaitable[None]]
SnapshotProvider = Callable[[], Sequence[Any]]


@dataclass
class _LaneJob:
    seq: int
    user_text: str
    body: TurnBody
    done: asyncio.Event = field(default_factory=asyncio.Event)
    result: Optional[str] = None
    error: Optional[BaseException] = None


class SessionLaneScheduler:
    """Runs one session's turns concurrently, commits them in order.

    Usage::

        scheduler = SessionLaneScheduler(max_lanes=2, commit=my_sink,
                                         snapshot_provider=my_history)
        await scheduler.submit("first question", run_turn_body)
        await scheduler.submit("second question", run_turn_body)
        await scheduler.aclose()  # drains; commits land in submit order
    """

    def __init__(
        self,
        *,
        max_lanes: int = 2,
        commit: CommitSink,
        snapshot_provider: Optional[SnapshotProvider] = None,
    ) -> None:
        self._max_lanes = max(1, int(max_lanes))
        self._commit = commit
        self._snapshot_provider = snapshot_provider or (lambda: [])
        self._locks = ResourceLockRegistry()
        self._seq = itertools.count()
        self._lane_slots = asyncio.Semaphore(self._max_lanes)
        self._lane_counter = itertools.count()
        self._jobs: Dict[int, _LaneJob] = {}
        self._next_commit = 0
        self._commit_cond = asyncio.Condition()
        self._tasks: List[asyncio.Task] = []
        self._closed = False

    @property
    def max_lanes(self) -> int:
        return self._max_lanes

    async def submit(self, user_text: str, body: TurnBody) -> asyncio.Task:
        """Enqueue one turn; returns the task tracking its lane.

        The task completes after the turn has been *committed* (not merely
        executed), so awaiting it observes the transcript order guarantee.
        """
        if self._closed:
            raise RuntimeError("SessionLaneScheduler is closed")
        seq = next(self._seq)
        job = _LaneJob(seq=seq, user_text=user_text, body=body)
        self._jobs[seq] = job
        task = asyncio.ensure_future(self._run_lane(job))
        self._tasks.append(task)
        return task

    async def _run_lane(self, job: _LaneJob) -> CommittedTurn:
        try:
            async with self._lane_slots:
                ctx = LaneContext(
                    seq=job.seq,
                    lane_index=next(self._lane_counter) % self._max_lanes,
                    user_text=job.user_text,
                    history=list(self._snapshot_provider()),
                    locks=self._locks,
                )
                try:
                    job.result = await job.body(ctx)
                except BaseException as exc:  # noqa: BLE001 - lane must still commit its slot
                    job.error = exc
        except BaseException as exc:  # noqa: BLE001 - cancelled while waiting for a lane slot
            if job.error is None:
                job.error = exc
        finally:
            job.done.set()
        # The commit must happen even when this lane's task was cancelled:
        # later lanes park behind this seq, so skipping it would stall them.
        return await asyncio.shield(self._commit_in_order(job))

    async def _commit_in_order(self, job: _LaneJob) -> CommittedTurn:
        # Wait until every earlier seq has committed, then commit this one.
        # Lanes that finish early park here; a cancelled/failed lane still
        # reaches this point via job.done so the chain never stalls.
        async with self._commit_cond:
            await self._commit_cond.wait_for(lambda: self._next_commit == job.seq)
            committed = CommittedTurn(
                seq=job.seq,
                user_text=job.user_text,
                assistant_text=job.result if job.error is None else None,
                error=job.error,
            )
            try:
                await self._commit(committed)
            finally:
                self._next_commit += 1
                self._commit_cond.notify_all()
            return committed

    async def aclose(self, *, cancel_pending: bool = False) -> None:
        """Drain all submitted lanes (or cancel them) and refuse new work."""
        self._closed = True
        if cancel_pending:
            for task in self._tasks:
                task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        await self._flush_uncommitted()

    async def _flush_uncommitted(self) -> None:
        """Commit placeholders for lanes whose task died before committing.

        A task cancelled before its coroutine ever ran cannot reach the
        ordered-commit chain; without this flush its seq would park every
        later lane forever.
        """
        for seq in sorted(self._jobs):
            if seq < self._next_commit:
                continue
            job = self._jobs[seq]
            committed = CommittedTurn(
                seq=seq,
                user_text=job.user_text,
                assistant_text=None,
                error=job.error or asyncio.CancelledError(),
            )
            await self._commit(committed)
            self._next_commit = seq + 1
