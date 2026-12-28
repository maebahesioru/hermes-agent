"""Behaviour contracts for the dashboard avatar routes (condition 7).

The persona pipeline renders into ``<hermes home>/assets/persona/``; the
routes must prefer the animated render, fall back to a static portrait,
report unavailability cleanly, and never serve files outside the persona
directory.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import HTTPException

from hermes_cli.web_routers import avatar


@pytest.fixture()
def persona(tmp_path, monkeypatch):
    directory = tmp_path / "assets" / "persona"
    directory.mkdir(parents=True)
    monkeypatch.setattr(avatar, "persona_dir", lambda: directory)
    return directory


def test_unavailable_when_persona_dir_empty(persona: Path):
    payload = avatar.describe_avatar(persona)
    assert payload["available"] is False
    assert payload["animated"] is None
    assert payload["static_url"] is None
    assert payload["assets"] == []


def test_animated_mp4_preferred_and_listed(persona: Path):
    (persona / "avatar_anim.mp4").write_bytes(b"\x00" * 8)
    (persona / "avatar.png").write_bytes(b"\x89PNG")
    payload = avatar.describe_avatar(persona)
    assert payload["available"] is True
    assert payload["animated"] == {
        "kind": "video",
        "url": "/api/avatar/assets/avatar_anim.mp4",
    }
    assert payload["static_url"] == "/api/avatar/assets/avatar.png"
    assert {a["name"] for a in payload["assets"]} == {"avatar_anim.mp4", "avatar.png"}


def test_gif_counts_as_animated_when_no_video(persona: Path):
    (persona / "avatar_anim.gif").write_bytes(b"GIF89a")
    payload = avatar.describe_avatar(persona)
    assert payload["animated"]["kind"] == "gif"


def test_non_media_files_are_not_listed(persona: Path):
    (persona / "notes.txt").write_text("not an avatar")
    (persona / "avatar.png").write_bytes(b"\x89PNG")
    payload = avatar.describe_avatar(persona)
    assert [a["name"] for a in payload["assets"]] == ["avatar.png"]


@pytest.mark.asyncio
async def test_asset_route_serves_present_file(persona: Path):
    (persona / "avatar_anim.gif").write_bytes(b"GIF89a")
    response = await avatar.get_avatar_asset("avatar_anim.gif")
    assert response.media_type == "image/gif"
    assert Path(response.path) == persona / "avatar_anim.gif"


@pytest.mark.asyncio
async def test_asset_route_rejects_traversal_and_unknown(persona: Path):
    for bad in ("../secret.txt", "..%2fsecret", "missing.png", "avatar.txt"):
        with pytest.raises(HTTPException) as excinfo:
            await avatar.get_avatar_asset(bad)
        assert excinfo.value.status_code == 404
