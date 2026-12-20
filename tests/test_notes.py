from __future__ import annotations

import pytest

from yiduan import notes as notes_mod


def test_add_and_list(tmp_path):
    p = tmp_path / "notes.jsonl"
    n = notes_mod.add_note(p, "乾为天", 5, "九五：飞龙在天，利见大人。高位宜守。", tags="高位,追涨")
    assert n["note_id"].startswith("n-") and len(n["note_id"]) == 10
    assert n["ben_gua"] == "乾为天" and n["moving_line"] == 5
    assert n["tags"] == ["高位", "追涨"]
    n2 = notes_mod.add_note(p, "坤", "-", "坤为地：厚德载物，宜守。")
    assert n2["ben_gua"] == "坤为地" and n2["moving_line"] is None
    loaded = notes_mod.load_notes(p)
    assert len(loaded) == 2 and loaded[0]["note_id"] == n["note_id"]
    assert "n-" in notes_mod.format_notes_list(loaded)


def test_validation_errors(tmp_path):
    p = tmp_path / "notes.jsonl"
    with pytest.raises(ValueError):
        notes_mod.add_note(p, "不存在", 1, "x")
    with pytest.raises(ValueError):
        notes_mod.add_note(p, "乾为天", 7, "x")
    with pytest.raises(ValueError):
        notes_mod.add_note(p, "乾为天", 1, "   ")
    with pytest.raises(ValueError):
        notes_mod.add_note(p, "乾为天", "-", "x", change_gua="火天大有")
    assert not p.exists() or notes_mod.load_notes(p) == []


def test_match_priority_and_dedupe():
    notes = [
        {"note_id": "n-line", "ben_gua": "乾为天", "moving_line": 5, "text": "动爻断辞", "tags": []},
        {"note_id": "n-all", "ben_gua": "乾为天", "moving_line": None, "text": "本卦通断", "tags": []},
        {"note_id": "n-change", "ben_gua": "火天大有", "moving_line": None, "text": "之卦通断", "tags": []},
        {"note_id": "n-other", "ben_gua": "坤为地", "moving_line": None, "text": "无关", "tags": []},
    ]
    hits = notes_mod.match_notes(notes, "乾为天", 5, "火天大有")
    assert [h["note_id"] for h in hits] == ["n-line", "n-all", "n-change"]
    assert [h["reason"] for h in hits] == ["本卦动爻", "本卦通断", "之卦通断"]
    hits2 = notes_mod.match_notes(notes, "乾为天", 2, "火天大有")
    assert [h["note_id"] for h in hits2] == ["n-all", "n-change"]
    assert notes_mod.match_notes(notes, "坎为水", 1, "水泽节") == []


def test_append_only(tmp_path):
    p = tmp_path / "notes.jsonl"
    notes_mod.add_note(p, "乾为天", 1, "a")
    notes_mod.add_note(p, "乾为天", 2, "b")
    lines = [l for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(lines) == 2
