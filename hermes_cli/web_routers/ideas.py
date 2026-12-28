"""Ideas dashboard routes (full-conditions fork, condition 6).

An ideas board for the dashboard: things Hermes (or the user) has not
done yet, things that look fun, and things that may be useful later.
This is the fork-side counterpart of the standalone Hermes WebUI
``/ideas`` page; both read and write the *same* store file so the two
UIs stay in sync:

    <hermes home>/webui/ideas.json

Store shape (version 1)::

    {"version": 1, "ideas": [
        {"id": str, "title": str, "reason": str, "category": str,
         "status": str, "source": str,
         "created_at": str, "updated_at": str},
        ...
    ]}

Categories and statuses are part of the shared data contract with the
WebUI page and the daily ideas generator cron, so they must not drift.
Status changes from the UI （やってみる / あとで / 却下 / 完了 /
未対応に戻す） are persisted to the store.

Candidate generation (``suggest_from_memory``) sweeps the profile's
memory files for lines that mention unfinished / future work and turns
them into deduped candidates. No LLM call is made; titles stay
verbatim from the memory lines (trimmed).
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException

from hermes_cli.web_routers._common import log as _log, scoped_to_thread
from hermes_constants import get_hermes_home

router = APIRouter()

CATEGORIES = ("未実施", "面白そう", "将来役立つ")
STATUSES = ("new", "accepted", "later", "rejected", "done")
STATUS_LABELS = {
    "new": "未対応",
    "accepted": "やってみる",
    "later": "あとで",
    "rejected": "却下",
    "done": "完了",
}

_LOCK = threading.Lock()

_SEED_IDEAS = [
    {
        "title": "Hermesの週次ふりかえりを自動で1枚にまとめる",
        "reason": "まだやってない。会話・作業履歴から今週の決定と残件を週1で要約できると、翌週の立ち上がりが速くなる。",
        "category": "未実施",
        "source": "sample",
    },
    {
        "title": "音声でアイデアを放り込む入口",
        "reason": "思いついた瞬間に喋って追加できると面白そうだし、アイデアの取りこぼしが減る。",
        "category": "面白そう",
        "source": "sample",
    },
    {
        "title": "長期未使用スキルの棚卸しアラート",
        "reason": "スキルは増え続けるので、長く使っていないものを検出できると将来の保守・整理が楽になる。",
        "category": "将来役立つ",
        "source": "sample",
    },
]


class IdeasError(ValueError):
    """Invalid idea payload (mapped to HTTP 400)."""


def _store_path() -> Path:
    return get_hermes_home() / "webui" / "ideas.json"


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime())


def _empty_store() -> Dict[str, Any]:
    return {"version": 1, "ideas": []}


def _load_unlocked() -> Dict[str, Any]:
    try:
        data = json.loads(_store_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return _empty_store()
    except Exception:
        return _empty_store()
    if not isinstance(data, dict) or not isinstance(data.get("ideas"), list):
        return _empty_store()
    return data


def _save_unlocked(data: Dict[str, Any]) -> None:
    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _ensure_seeded_unlocked(data: Dict[str, Any]) -> Dict[str, Any]:
    if data["ideas"]:
        return data
    now = _now_iso()
    for seed in _SEED_IDEAS:
        data["ideas"].append(
            {
                "id": uuid.uuid4().hex[:12],
                "title": seed["title"],
                "reason": seed["reason"],
                "category": seed["category"],
                "status": "new",
                "source": seed["source"],
                "created_at": now,
                "updated_at": now,
            }
        )
    _save_unlocked(data)
    return data


def list_payload() -> Dict[str, Any]:
    with _LOCK:
        data = _ensure_seeded_unlocked(_load_unlocked())
    ideas = sorted(data["ideas"], key=lambda i: i.get("created_at", ""), reverse=True)
    return {
        "ideas": ideas,
        "categories": list(CATEGORIES),
        "statuses": {k: STATUS_LABELS[k] for k in STATUSES},
        "store": str(_store_path()),
    }


def _clean_text(value: Any, *, field: str, max_len: int) -> str:
    text = str(value or "").strip()
    if not text:
        raise IdeasError(f"{field} is required")
    return text[:max_len]


def add_idea(body: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(body, dict):
        raise IdeasError("JSON body must be an object")
    title = _clean_text(body.get("title"), field="title", max_len=200)
    reason = _clean_text(body.get("reason"), field="reason", max_len=1000)
    category = str(body.get("category") or "面白そう").strip()
    if category not in CATEGORIES:
        raise IdeasError(f"category must be one of {list(CATEGORIES)}")
    source = _clean_text(body.get("source") or "manual", field="source", max_len=50)
    now = _now_iso()
    idea = {
        "id": uuid.uuid4().hex[:12],
        "title": title,
        "reason": reason,
        "category": category,
        "status": "new",
        "source": source,
        "created_at": now,
        "updated_at": now,
    }
    with _LOCK:
        data = _ensure_seeded_unlocked(_load_unlocked())
        data["ideas"].append(idea)
        _save_unlocked(data)
    return {"idea": idea}


def set_status(body: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(body, dict):
        raise IdeasError("JSON body must be an object")
    idea_id = str(body.get("id") or "").strip()
    status = str(body.get("status") or "").strip()
    if status not in STATUSES:
        raise IdeasError(f"status must be one of {list(STATUSES)}")
    with _LOCK:
        data = _ensure_seeded_unlocked(_load_unlocked())
        for idea in data["ideas"]:
            if idea.get("id") == idea_id:
                idea["status"] = status
                idea["updated_at"] = _now_iso()
                _save_unlocked(data)
                return {"idea": idea}
    raise IdeasError("idea not found")


# ── Candidate generation from Hermes memory ─────────────────────────

_MEMORY_KEYWORDS = ("未確認", "未実施", "未了", "残り", "今後", "TODO", "todo", "待ち", "未定", "検討")


def _memory_files() -> List[Path]:
    home = get_hermes_home()
    return [home / "memories" / "MEMORY.md", home / "memories" / "USER.md"]


def _candidate_title(line: str) -> str:
    text = re.sub(r"^[\s\-*#•・]+", "", line).strip()
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    return text[:120]


def suggest_from_memory(limit: int = 20) -> Dict[str, Any]:
    """Sweep the profile's memory files for unfinished/future lines."""
    with _LOCK:
        data = _ensure_seeded_unlocked(_load_unlocked())
        existing = {str(i.get("title", "")) for i in data["ideas"]}
        added: List[Dict[str, Any]] = []
        now = _now_iso()
        for path in _memory_files():
            if len(added) >= limit:
                break
            try:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for line in lines:
                if len(added) >= limit:
                    break
                if not any(k in line for k in _MEMORY_KEYWORDS):
                    continue
                title = _candidate_title(line)
                if len(title) < 8 or title in existing:
                    continue
                existing.add(title)
                idea = {
                    "id": uuid.uuid4().hex[:12],
                    "title": title,
                    "reason": f"Hermesのメモリ（{path.name}）で未完了・将来に触れた行から自動抽出。内容を確認してから採用してね。",
                    "category": "将来役立つ",
                    "status": "new",
                    "source": "hermes-memory",
                    "created_at": now,
                    "updated_at": now,
                }
                data["ideas"].append(idea)
                added.append(idea)
        if added:
            _save_unlocked(data)
    return {"added": added, "added_count": len(added)}


# ── Routes ───────────────────────────────────────────────────────────


def _bad_request(exc: IdeasError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


@router.get("/api/ideas")
async def get_ideas(profile: Optional[str] = None):
    return await scoped_to_thread(profile, list_payload)


@router.post("/api/ideas")
async def post_idea(body: Dict[str, Any], profile: Optional[str] = None):
    try:
        return await scoped_to_thread(profile, lambda: add_idea(body))
    except IdeasError as exc:
        raise _bad_request(exc) from exc


@router.post("/api/ideas/status")
async def post_idea_status(body: Dict[str, Any], profile: Optional[str] = None):
    try:
        return await scoped_to_thread(profile, lambda: set_status(body))
    except IdeasError as exc:
        raise _bad_request(exc) from exc


@router.post("/api/ideas/suggest")
async def post_idea_suggest(profile: Optional[str] = None):
    return await scoped_to_thread(profile, suggest_from_memory)


_log.debug("ideas router ready")
