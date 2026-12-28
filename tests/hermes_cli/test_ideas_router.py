"""Tests for the dashboard Ideas board store (web_routers/ideas.py).

The store file is shared with the standalone Hermes WebUI /ideas page
(``<hermes home>/webui/ideas.json``); these tests pin the data contract:
seed-on-empty, add/status validation, and memory-suggest dedupe.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hermes_cli.web_routers import ideas


@pytest.fixture()
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(ideas, "get_hermes_home", lambda: tmp_path)
    return tmp_path


def test_list_seeds_empty_store(home: Path):
    payload = ideas.list_payload()
    assert len(payload["ideas"]) == 3
    assert set(payload["categories"]) == set(ideas.CATEGORIES)
    assert payload["statuses"]["new"] == "未対応"
    store = home / "webui" / "ideas.json"
    assert store.exists()
    data = json.loads(store.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert all(i["status"] == "new" for i in data["ideas"])


def test_add_and_set_status(home: Path):
    ideas.list_payload()
    added = ideas.add_idea(
        {"title": "新しい案", "reason": "理由", "category": "面白そう"}
    )
    idea = added["idea"]
    assert idea["status"] == "new"
    updated = ideas.set_status({"id": idea["id"], "status": "accepted"})
    assert updated["idea"]["status"] == "accepted"
    payload = ideas.list_payload()
    assert any(i["id"] == idea["id"] for i in payload["ideas"])


def test_add_rejects_bad_input(home: Path):
    with pytest.raises(ideas.IdeasError):
        ideas.add_idea({"title": "", "reason": "x"})
    with pytest.raises(ideas.IdeasError):
        ideas.add_idea({"title": "t", "reason": "r", "category": "存在しない"})
    with pytest.raises(ideas.IdeasError):
        ideas.set_status({"id": "nope", "status": "bogus"})
    with pytest.raises(ideas.IdeasError):
        ideas.set_status({"id": "nope", "status": "done"})


def test_suggest_from_memory_dedupes(home: Path):
    mem = home / "memories"
    mem.mkdir(parents=True)
    (mem / "MEMORY.md").write_text(
        "- 残り: テスト用の未実施タスクを片付ける\n- 今日は晴れ\n",
        encoding="utf-8",
    )
    first = ideas.suggest_from_memory()
    assert first["added_count"] == 1
    assert first["added"][0]["source"] == "hermes-memory"
    second = ideas.suggest_from_memory()
    assert second["added_count"] == 0
