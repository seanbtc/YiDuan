from __future__ import annotations

import json

import pytest

from yiduan.record import RecordStore


def _rec(**kw):
    base = {
        "question": "测试问题？",
        "template": "free",
        "template_label": "自由提问",
        "ben_gua": "乾为天",
        "change_gua": "火天大有",
        "moving_line": 5,
        "moving_line_title": "九五",
        "ben_lines": [1, 1, 1, 1, 1, 1],
        "change_lines": [1, 1, 1, 1, 0, 1],
        "source": "cli",
    }
    base.update(kw)
    return base


def test_add_get_list_prefix(tmp_path):
    st = RecordStore(tmp_path / "r.db", tmp_path / "r.jsonl")
    try:
        r1 = st.add(_rec(record_id="r-20261220-100000-aaaa", created_at="2026-12-20T10:00:00+08:00"))
        assert r1["question_norm"] == "测试问题"
        assert st.get(r1["record_id"])["ben_gua"] == "乾为天"
        assert st.get("r-20261220-100000")["record_id"] == r1["record_id"]
        assert st.get("nope") is None
        rows = st.list(limit=5)
        assert len(rows) == 1
        # JSONL 镜像
        lines = (tmp_path / "r.jsonl").read_text(encoding="utf-8").splitlines()
        assert len(lines) == 1 and json.loads(lines[0])["record_id"] == r1["record_id"]
    finally:
        st.close()


def test_prefix_ambiguous(tmp_path):
    st = RecordStore(tmp_path / "r.db", tmp_path / "r.jsonl")
    try:
        st.add(_rec(record_id="r-x-1", created_at="2026-12-20T10:00:00+08:00", question="q1"))
        st.add(_rec(record_id="r-x-2", created_at="2026-12-20T10:01:00+08:00", question="q2"))
        with pytest.raises(ValueError):
            st.get("r-x")
    finally:
        st.close()


def test_repeated_detection(tmp_path):
    st = RecordStore(tmp_path / "r.db", tmp_path / "r.jsonl")
    try:
        r1 = st.add(_rec(question="现在能追多吗？", created_at="2026-12-20T10:00:00+08:00"))
        r2 = st.add(_rec(question="现在能追多吗", created_at="2026-12-20T12:00:00+08:00"))
        assert r1.get("repeated_of") is None
        assert r2["repeated_of"] == r1["record_id"]
        r3 = st.add(_rec(question="别的问题", created_at="2026-12-20T12:05:00+08:00"))
        assert r3.get("repeated_of") is None
        r4 = st.add(_rec(question="现在能追多吗？", created_at="2026-12-21T11:30:00+08:00"))
        assert r4.get("repeated_of") == r2["record_id"]  # 24h 窗口内最近一条
        r5 = st.add(_rec(question="现在能追多吗？", created_at="2026-12-23T13:00:00+08:00"))
        assert r5.get("repeated_of") is None  # 超过 24h
    finally:
        st.close()


def test_migrate_adds_usage_columns(tmp_path):
    import sqlite3
    db = tmp_path / "old.db"
    conn = sqlite3.connect(str(db))
    conn.executescript(
        "CREATE TABLE records (record_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, "
        "question TEXT NOT NULL, question_norm TEXT NOT NULL);"
        "CREATE TABLE kv (key TEXT PRIMARY KEY, value TEXT);"
    )
    conn.commit()
    conn.close()
    st = RecordStore(db, tmp_path / "old.jsonl")
    try:
        cols = {row[1] for row in st.conn.execute("PRAGMA table_info(records)").fetchall()}
        assert {"caster", "intent", "matter", "status_note", "preamble",
                "usage_rules_version", "usage_rules_sha256"} <= cols
    finally:
        st.close()


def test_mark_and_kv(tmp_path):
    st = RecordStore(tmp_path / "r.db", tmp_path / "r.jsonl")
    try:
        r = st.add(_rec(record_id="r-mark-1", created_at="2026-12-20T10:00:00+08:00"))
        m = st.mark("r-mark-1", helpful="有用", note="提醒我别追高")
        assert m["user_mark"] == "yes" and m["user_note"] == "提醒我别追高"
        m2 = st.mark("r-mark-1", helpful="no")
        assert m2["user_mark"] == "no"
        with pytest.raises(ValueError):
            st.mark("r-mark-1", helpful="maybe")
        with pytest.raises(ValueError):
            st.mark("missing", helpful="yes")
        st.kv_set("telegram_offset", 123)
        assert st.kv_get("telegram_offset") == "123"
    finally:
        st.close()
