import random

import agent.i18n as i18n

from gateway.status_phrases import (
    choose_status_phrase,
    resolve_status_phrase_catalog,
)


def _patch_language(monkeypatch, lang, mapping):
    monkeypatch.setattr(i18n, "get_language", lambda: lang)
    monkeypatch.setattr(i18n, "t", lambda key, lang=None, **kw: mapping.get(key, key))


def test_status_phrases_localized_when_language_supplies_both_surfaces(monkeypatch):
    _patch_language(monkeypatch, "ja", {
        "gateway.status_phrases.status": "まだ対応中です, 結果を待っています",
        "gateway.status_phrases.generic": "対応します, 今確認しています",
    })

    catalog = resolve_status_phrase_catalog({}, "whatsapp")

    assert catalog["status"] == ["まだ対応中です", "結果を待っています"]
    assert catalog["generic"] == ["対応します", "今確認しています"]
    msg = choose_status_phrase("status", catalog=catalog, rng=random.Random(0))
    assert msg in catalog["status"]


def test_status_phrases_fall_back_to_english_when_translation_partial(monkeypatch):
    _patch_language(monkeypatch, "ja", {
        "gateway.status_phrases.status": "まだ対応中です",
        # generic missing -> t() returns the bare key, like a real i18n miss
    })

    catalog = resolve_status_phrase_catalog({}, "whatsapp")

    assert "まだ対応中です" not in catalog["status"]
    assert catalog["status"]  # English built-ins still resolve




def test_status_phrase_does_not_leak_raw_preview_or_args():
    msg = choose_status_phrase(
        "status",
        preview="actual private scratch text should not be sent",
        args={"secret": "SECRET-123"},
        rng=random.Random(4),
    )

    assert "actual private scratch" not in msg
    assert "SECRET-123" not in msg
    assert msg


def test_status_phrase_path_can_load_relative_directory(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    phrase_dir = tmp_path / "phrase-catalog"
    phrase_dir.mkdir()
    (phrase_dir / "01-status.yaml").write_text("status:\n  - relative dir status text\n", encoding="utf-8")

    catalog = resolve_status_phrase_catalog(
        {"display": {"status_phrases": {"path": "phrase-catalog"}}},
        "whatsapp",
    )

    assert "relative dir status text" in catalog["status"]


def test_choose_status_phrase_uses_custom_catalog_without_leaking_args():
    catalog = resolve_status_phrase_catalog(
        {"display": {"status_phrases": {"mode": "replace", "status": ["custom safe status text"]}}},
        "whatsapp",
    )

    msg = choose_status_phrase(
        "status",
        args={"query": "SECRET SEARCH"},
        catalog=catalog,
    )

    assert msg == "custom safe status text"
    assert "SECRET" not in msg
