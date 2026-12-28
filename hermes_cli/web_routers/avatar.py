"""Avatar dashboard routes (full-conditions fork, condition 7).

The persona pipeline (``make_avatar_anim.py`` in the hermes-self-extension
skill) renders an animated avatar into::

    <hermes home>/assets/persona/

(``avatar_anim.mp4`` / ``avatar_anim.gif`` plus any static portrait such as
``avatar.png``). Generation existed upstream; what was missing is a way to
*show* it. These routes expose the assets to the dashboard:

* ``GET /api/avatar`` — what is available (animated preferred over static).
* ``GET /api/avatar/assets/{name}`` — serve one asset file. The name must be
  a plain basename of a file actually present in the persona directory, so
  the route can never be coaxed into reading anything outside it.

Auth is the dashboard's own gate middleware, same as every other router.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from hermes_constants import get_hermes_home

router = APIRouter()

_MEDIA_TYPES = {
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".gif": "image/gif",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

# Preference order when several animated renders exist.
_ANIMATED_NAMES = ("avatar_anim.mp4", "avatar_anim.webm", "avatar_anim.gif")
_STATIC_NAMES = ("avatar.png", "avatar.jpg", "avatar.jpeg", "avatar.webp", "avatar.gif")


def persona_dir() -> Path:
    return get_hermes_home() / "assets" / "persona"


def _present(directory: Path, names: tuple[str, ...]) -> Optional[Path]:
    for name in names:
        candidate = directory / name
        if candidate.is_file():
            return candidate
    return None


def describe_avatar(directory: Optional[Path] = None) -> Dict[str, Any]:
    """The /api/avatar payload for the persona assets in ``directory``."""
    directory = directory or persona_dir()
    animated = _present(directory, _ANIMATED_NAMES)
    static = _present(directory, _STATIC_NAMES)
    assets: List[Dict[str, str]] = []
    if directory.is_dir():
        for path in sorted(directory.iterdir()):
            if path.is_file() and path.suffix.lower() in _MEDIA_TYPES:
                assets.append({"name": path.name, "url": f"/api/avatar/assets/{path.name}"})
    payload: Dict[str, Any] = {
        "available": bool(animated or static),
        "animated": None,
        "static_url": f"/api/avatar/assets/{static.name}" if static else None,
        "assets": assets,
    }
    if animated is not None:
        payload["animated"] = {
            "kind": "video" if animated.suffix.lower() in {".mp4", ".webm"} else "gif",
            "url": f"/api/avatar/assets/{animated.name}",
        }
    return payload


@router.get("/api/avatar")
async def get_avatar() -> Dict[str, Any]:
    return describe_avatar()


@router.get("/api/avatar/assets/{name}")
async def get_avatar_asset(name: str) -> FileResponse:
    # Basename only, and the file must really live in the persona dir.
    if name != Path(name).name or name.startswith("."):
        raise HTTPException(status_code=404, detail="avatar asset not found")
    path = persona_dir() / name
    media_type = _MEDIA_TYPES.get(path.suffix.lower())
    if media_type is None or not path.is_file():
        raise HTTPException(status_code=404, detail="avatar asset not found")
    return FileResponse(path, media_type=media_type)
