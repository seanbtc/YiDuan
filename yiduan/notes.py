"""自录断辞库（append-only JSONL）。

每条：
{
  "note_id": "n-xxxxxxxx",
  "ben_gua": "乾为天",
  "moving_line": 5 | null,
  "change_gua": null | "火天大有",
  "text": "自录断辞原文",
  "tags": ["高位", "追涨"],
  "created_at": "2026-12-20T...+08:00"
}
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import hexagram

BJT = timezone(timedelta(hours=8))
BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_NOTES_PATH = BASE_DIR / "data" / "notes.jsonl"


def now_iso() -> str:
    return datetime.now(BJT).isoformat(timespec="seconds")


def load_notes(path=None) -> list[dict]:
    p = Path(path) if path else DEFAULT_NOTES_PATH
    if not p.exists():
        return []
    notes = []
    for lineno, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError as exc:
            raise ValueError(f"notes 第 {lineno} 行 JSON 非法: {exc}") from exc
        if not isinstance(item, dict) or not item.get("note_id"):
            raise ValueError(f"notes 第 {lineno} 行缺少 note_id")
        notes.append(item)
    return notes


def _next_id(existing: set[str]) -> str:
    for _ in range(20):
        candidate = "n-" + uuid.uuid4().hex[:8]
        if candidate not in existing:
            return candidate
    raise RuntimeError("无法生成唯一 note_id")


def add_note(path, ben_gua: str, moving_line, text: str, tags=None, change_gua=None) -> dict:
    p = Path(path) if path else DEFAULT_NOTES_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    gua = hexagram.resolve_name(ben_gua)
    if moving_line in ("", "-", "0", "通", "通断", None):
        line = None
    else:
        try:
            line = int(moving_line)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"爻位需为 1..6 或 -（通断）: {moving_line!r}") from exc
        if not 1 <= line <= 6:
            raise ValueError(f"爻位需为 1..6 或 -（通断）: {moving_line!r}")
    body = str(text or "").strip()
    if not body:
        raise ValueError("断辞文本不能为空")
    if len(body) > 2000:
        raise ValueError("断辞文本过长（≤2000 字）")
    if isinstance(tags, str):
        tag_list = [t.strip() for t in tags.replace("，", ",").split(",") if t.strip()]
    elif tags:
        tag_list = [str(t).strip() for t in tags if str(t).strip()]
    else:
        tag_list = []
    change = hexagram.resolve_name(change_gua) if change_gua else None
    if line is None and change is not None:
        raise ValueError("通断（无动爻）不需要指定之卦")

    existing = load_notes(p)
    note = {
        "note_id": _next_id({n["note_id"] for n in existing}),
        "ben_gua": gua,
        "moving_line": line,
        "change_gua": change,
        "text": body,
        "tags": tag_list,
        "created_at": now_iso(),
    }
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(note, ensure_ascii=False) + "\n")
    return note


def match_notes(notes: list[dict], ben_gua: str, moving_line, change_gua: str | None) -> list[dict]:
    """按优先级匹配：① 本卦+动爻 → ② 本卦通断 → ③ 之卦通断。

    返回 [{note_id, ben_gua, moving_line, text, tags, reason}]（去重保序）。
    """
    hits: list[dict] = []
    seen: set[str] = set()

    def _push(note: dict, reason: str) -> None:
        if note["note_id"] in seen:
            return
        seen.add(note["note_id"])
        hits.append({
            "note_id": note["note_id"],
            "ben_gua": note.get("ben_gua"),
            "moving_line": note.get("moving_line"),
            "text": note.get("text", ""),
            "tags": list(note.get("tags") or []),
            "reason": reason,
        })

    for n in notes:
        if n.get("ben_gua") == ben_gua and n.get("moving_line") == moving_line:
            _push(n, "本卦动爻")
    for n in notes:
        if n.get("ben_gua") == ben_gua and n.get("moving_line") is None:
            _push(n, "本卦通断")
    if change_gua:
        for n in notes:
            if n.get("ben_gua") == change_gua and n.get("moving_line") is None:
                _push(n, "之卦通断")
    return hits


def format_notes_list(notes: list[dict]) -> str:
    if not notes:
        return "（自录断辞库为空；用 /断辞 卦名 爻位 文本 或 CLI notes add 添加）"
    lines = []
    for n in notes:
        line = "通断" if n.get("moving_line") is None else f"第{n['moving_line']}爻"
        tags = (" [" + ",".join(n.get("tags") or []) + "]") if n.get("tags") else ""
        lines.append(f"{n['note_id']} · {n['ben_gua']} · {line}{tags} · {n['text'][:60]}")
    return "\n".join(lines)
