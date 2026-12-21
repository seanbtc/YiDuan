"""记录存储（SQLite 主 + JSONL 镜像；append-only）。

表：
- records: 每次起卦一条（含问题/seed/卦象/自录断辞命中/AI 元信息/用户标记）
- kv: 键值（Telegram getUpdates offset 等）
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import hexagram
from .notes import BJT, now_iso

BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = BASE_DIR / "runtime" / "records.db"
DEFAULT_JSONL_PATH = BASE_DIR / "runtime" / "records.jsonl"

_COLUMNS = [
    "record_id", "created_at", "question", "question_norm", "template", "template_label",
    "mode", "caster", "intent", "matter", "status_note", "preamble", "usage_rules_version", "usage_rules_sha256",
    "method", "rules_version", "rules_sha256", "seed", "left_counts",
    "upper", "lower", "moving_line", "moving_line_title", "ben_gua", "change_gua",
    "ben_lines", "change_lines", "change_line_title",
    "notes_hit", "ai_status", "ai_enabled", "ai_model", "ai_json", "ai_error",
    "ai_usage", "prompt_hash", "latency_ms", "tendency",
    "repeated_of", "user_mark", "user_note", "source", "chat_id", "user_id",
]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
    record_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    question TEXT NOT NULL,
    question_norm TEXT NOT NULL,
    template TEXT,
    template_label TEXT,
    mode TEXT,
    caster TEXT,
    intent TEXT,
    matter TEXT,
    status_note TEXT,
    preamble TEXT,
    usage_rules_version TEXT,
    usage_rules_sha256 TEXT,
    method TEXT,
    rules_version TEXT,
    rules_sha256 TEXT,
    seed TEXT,
    left_counts TEXT,
    upper INTEGER,
    lower INTEGER,
    moving_line INTEGER,
    moving_line_title TEXT,
    ben_gua TEXT,
    change_gua TEXT,
    ben_lines TEXT,
    change_lines TEXT,
    change_line_title TEXT,
    notes_hit TEXT,
    ai_status TEXT,
    ai_enabled INTEGER,
    ai_model TEXT,
    ai_json TEXT,
    ai_error TEXT,
    ai_usage TEXT,
    prompt_hash TEXT,
    latency_ms INTEGER,
    tendency TEXT,
    repeated_of TEXT,
    user_mark TEXT,
    user_note TEXT,
    source TEXT,
    chat_id TEXT,
    user_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_records_created ON records(created_at DESC);
CREATE TABLE IF NOT EXISTS kv (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""

_JSON_FIELDS = {"left_counts", "ben_lines", "change_lines", "notes_hit", "ai_json", "ai_usage"}


class RecordStore:
    def __init__(self, db_path=None, jsonl_path=None):
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.jsonl_path = Path(jsonl_path) if jsonl_path else DEFAULT_JSONL_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA)
        self._migrate()
        self.conn.commit()

    def _migrate(self) -> None:
        """旧库补列（v0.1 记录库 → 用占规范字段）。"""
        existing = {row["name"] for row in self.conn.execute("PRAGMA table_info(records)").fetchall()}
        for col in ("mode", "caster", "intent", "matter", "status_note", "preamble",
                    "usage_rules_version", "usage_rules_sha256"):
            if col not in existing:
                self.conn.execute(f"ALTER TABLE records ADD COLUMN {col} TEXT")

    def close(self) -> None:
        try:
            self.conn.close()
        except Exception:  # noqa: BLE001
            pass

    # ---- kv ----
    def kv_get(self, key: str, default=None):
        row = self.conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return default if row is None else row["value"]

    def kv_set(self, key: str, value) -> None:
        self.conn.execute(
            "INSERT INTO kv(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)),
        )
        self.conn.commit()

    # ---- records ----
    def _new_id(self) -> str:
        stamp = datetime.now(BJT).strftime("%Y%m%d-%H%M%S")
        for _ in range(20):
            candidate = f"r-{stamp}-{uuid.uuid4().hex[:4]}"
            row = self.conn.execute(
                "SELECT 1 FROM records WHERE record_id=?", (candidate,)
            ).fetchone()
            if row is None:
                return candidate
        raise RuntimeError("无法生成唯一 record_id")

    def _encode(self, value):
        if value is None:
            return None
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        return value

    def _decode_row(self, row) -> dict:
        out = dict(row)
        for key in _JSON_FIELDS:
            val = out.get(key)
            if isinstance(val, str) and val:
                try:
                    out[key] = json.loads(val)
                except ValueError:
                    pass
        if out.get("ai_enabled") is not None:
            out["ai_enabled"] = bool(out["ai_enabled"])
        return out

    def add(self, record: dict) -> dict:
        rec = dict(record)
        rec.setdefault("created_at", now_iso())
        rec.setdefault("record_id", self._new_id())
        rec["question_norm"] = hexagram.normalize_question(rec.get("question", ""))

        # 重占识别：同问题 24h 内已有记录 → 指向最近一条
        if not rec.get("repeated_of"):
            try:
                created = datetime.fromisoformat(rec["created_at"])
            except ValueError:
                created = datetime.now(BJT)
            cutoff = (created - timedelta(hours=24)).isoformat(timespec="seconds")
            row = self.conn.execute(
                "SELECT record_id FROM records WHERE question_norm=? AND created_at>=? "
                "AND created_at<=? ORDER BY created_at DESC, rowid DESC LIMIT 1",
                (rec["question_norm"], cutoff, rec["created_at"]),
            ).fetchone()
            if row is not None:
                rec["repeated_of"] = row["record_id"]

        cols = [c for c in _COLUMNS if c in rec]
        values = [self._encode(rec.get(c)) for c in cols]
        placeholders = ",".join("?" for _ in cols)
        self.conn.execute(
            f"INSERT INTO records({','.join(cols)}) VALUES({placeholders})", values
        )
        self.conn.commit()

        # JSONL 镜像（append-only；标记等后续变更只在 SQLite）
        self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        with self.jsonl_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    def get(self, record_id: str):
        rid = str(record_id or "").strip()
        if not rid:
            return None
        row = self.conn.execute(
            "SELECT * FROM records WHERE record_id=?", (rid,)
        ).fetchone()
        if row is not None:
            return self._decode_row(row)
        escaped = rid.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = self.conn.execute(
            "SELECT * FROM records WHERE record_id LIKE ? ESCAPE '\\' "
            "ORDER BY created_at DESC, rowid DESC LIMIT 3",
            (escaped + "%",),
        ).fetchall()
        if len(rows) == 1:
            return self._decode_row(rows[0])
        if len(rows) > 1:
            names = ", ".join(r["record_id"] for r in rows)
            raise ValueError(f"记录前缀不唯一: {rid} → {names}")
        return None

    def list(self, limit: int = 20, since_hours: float | None = None) -> list[dict]:
        limit = max(1, min(int(limit), 200))
        if since_hours is not None:
            cutoff = (datetime.now(BJT) - timedelta(hours=float(since_hours))).isoformat(
                timespec="seconds"
            )
            rows = self.conn.execute(
                "SELECT * FROM records WHERE created_at>=? ORDER BY created_at DESC, rowid DESC LIMIT ?",
                (cutoff, limit),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM records ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._decode_row(r) for r in rows]

    def all(self, since_days: float | None = None) -> list[dict]:
        if since_days is not None:
            cutoff = (datetime.now(BJT) - timedelta(days=float(since_days))).isoformat(
                timespec="seconds"
            )
            rows = self.conn.execute(
                "SELECT * FROM records WHERE created_at>=? ORDER BY created_at ASC, rowid ASC",
                (cutoff,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM records ORDER BY created_at ASC, rowid ASC"
            ).fetchall()
        return [self._decode_row(r) for r in rows]

    def mark(self, record_id: str, helpful: str | None = None, note: str | None = None) -> dict:
        rec = self.get(record_id)
        if rec is None:
            raise ValueError(f"记录不存在: {record_id}")
        updates, params = [], []
        if helpful is not None:
            val = str(helpful).strip().lower()
            if val in ("yes", "y", "有用", "1", "true"):
                val = "yes"
            elif val in ("no", "n", "没用", "0", "false"):
                val = "no"
            else:
                raise ValueError("helpful 需为 yes/有用 或 no/没用")
            updates.append("user_mark=?")
            params.append(val)
            rec["user_mark"] = val
        if note is not None:
            updates.append("user_note=?")
            params.append(str(note))
            rec["user_note"] = str(note)
        if updates:
            params.append(rec["record_id"])
            self.conn.execute(
                f"UPDATE records SET {', '.join(updates)} WHERE record_id=?", params
            )
            self.conn.commit()
        return rec
