"""问题模板配置与决策参考卡渲染（纯文本，适合 Telegram / 终端）。"""
from __future__ import annotations

import json
from pathlib import Path

from . import hexagram, modes

BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_QUESTIONS_PATH = BASE_DIR / "config" / "questions.json"

DISCLAIMER = "仅作个人决策参考，不构成投资建议或交易指令；本程序不连接交易系统，不自动下单。"


def load_questions(path=None) -> dict:
    p = Path(path) if path else DEFAULT_QUESTIONS_PATH
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data.get("templates"), dict) or not data["templates"]:
        raise ValueError("questions 配置缺少 templates")
    data.setdefault("default", "free")
    return data


def resolve_template(qcfg: dict, key_or_alias: str) -> tuple[str, dict]:
    raw = str(key_or_alias or "").strip()
    templates = qcfg["templates"]
    if not raw:
        raw = qcfg.get("default", "free")
    if raw in templates:
        return raw, templates[raw]
    for key, tpl in templates.items():
        if raw == tpl.get("label") or raw in (tpl.get("aliases") or []):
            return key, tpl
    raise ValueError(f"未知模板: {raw!r}（可用: {', '.join(templates)}）")


def list_templates(qcfg: dict) -> str:
    lines = []
    for key, tpl in qcfg["templates"].items():
        aliases = "/".join(tpl.get("aliases") or [])
        lines.append(f"{key} · {tpl.get('label')}" + (f"（别名 {aliases}）" if aliases else ""))
    return "\n".join(lines)


def render_diagram(lines6, moving_line=None) -> str:
    """六爻图（上爻在最上）。"""
    out = []
    for pos in range(6, 0, -1):
        title = hexagram.line_title(lines6, pos)
        bar = "━━━━━━" if lines6[pos - 1] else "━━  ━━"
        mark = "  ← 动" if moving_line == pos else ""
        out.append(f"{title} {bar}{mark}")
    return "\n".join(out)


def _section(title: str) -> str:
    return f"\n【{title}】"


def render_card(record: dict, template: dict | None = None) -> str:
    """从记录渲染决策参考卡（可用于 /看 回看，无需重算）。"""
    template = template or {}
    ben_lines = record.get("ben_lines") or []
    change_lines = record.get("change_lines") or []
    moving = record.get("moving_line")
    lines = []
    lines.append(f"【YiDuan · 决策参考】{record.get('record_id', '')}")
    lines.append(f"时间：{record.get('created_at', '')} · 来源：{record.get('source', '')}")
    try:
        mode_info = modes.info(record.get("mode") or "trade")
    except ValueError:
        mode_info = modes.info("trade")
    lines.append(f"模式：{mode_info['label']}（{mode_info['key']}）")
    caster = record.get("caster") or ""
    intent = record.get("intent") or ""
    matter = record.get("matter") or record.get("question", "")
    status_note = record.get("status_note") or ""
    if caster or intent:
        lines.append(f"【占前告】占问者：{caster or '-'}；准备进行：{intent or '-'}")
        lines.append(f"占问事项：{matter}")
        if status_note:
            lines.append(f"现状：{status_note}")
    else:
        lines.append(f"问题：{matter}")
        if status_note:
            lines.append(f"现状：{status_note}")
    tpl_label = record.get("template_label") or template.get("label") or record.get("template", "")
    lines.append(f"模板：{record.get('template', '')}（{tpl_label}）")

    lines.append(_section("卦象"))
    lines.append(
        f"本卦：{record.get('ben_gua', '')} · 动爻：{record.get('moving_line_title', '')}"
        f"（第{moving}爻）· 之卦：{record.get('change_gua', '')}"
    )
    if ben_lines:
        lines.append(render_diagram(ben_lines, moving_line=moving))
    if change_lines:
        lines.append("— 之卦 —")
        lines.append(render_diagram(change_lines))

    lines.append(_section("自录断辞"))
    hits = record.get("notes_hit") or []
    if hits:
        for n in hits:
            lines.append(f"- [{n.get('note_id')} · {n.get('reason', '')}] {n.get('text', '')}")
    else:
        lines.append("（无命中自录断辞）")

    lines.append(_section("AI 解读"))
    ai_status = record.get("ai_status")
    ai_json = record.get("ai_json")
    if ai_status == "ok" and isinstance(ai_json, dict):
        model = record.get("ai_model") or "未知"
        lines.append(f"模型：{model}（参考性解读，非投资建议）")
        lines.append(f"卦象：{ai_json.get('gua_xiang', '')}")
        lines.append(f"解读：{ai_json.get('reading', '')}")
        lines.append(f"倾向：{ai_json.get('tendency', '')}")
        if ai_json.get("key_points"):
            lines.append("要点：")
            lines.extend(f"- {x}" for x in ai_json["key_points"])
        if ai_json.get("risks"):
            lines.append("风险提醒：")
            lines.extend(f"- {x}" for x in ai_json["risks"])
        qs = ai_json.get("reflection_questions") or []
        if not qs:
            qs = template.get("reflection_questions") or []
        if qs:
            lines.append("反思问题：")
            lines.extend(f"{i}. {q}" for i, q in enumerate(qs, 1))
        if ai_json.get("discipline_checks"):
            lines.append("纪律检查：")
            lines.extend(f"- {x}" for x in ai_json["discipline_checks"])
        if ai_json.get("citations"):
            lines.append("引用（自录断辞）：")
            for c in ai_json["citations"]:
                lines.append(f"- {c.get('note_id')}: {c.get('quote')}")
    else:
        reason_map = {
            "disabled": "AI 解读未启用",
            "unavailable": "AI 服务不可用",
            "invalid": "AI 输出不是合法 JSON",
            "rejected": "AI 输出未通过合规校验",
        }
        reason = reason_map.get(ai_status, ai_status or "未解读")
        lines.append(f"{reason}，已回退为卦象 + 模板问题。")
        if record.get("ai_error"):
            lines.append(f"原因：{record['ai_error']}")
        qs = template.get("reflection_questions") or []
        if qs:
            lines.append("反思问题（模板）：")
            lines.extend(f"{i}. {q}" for i, q in enumerate(qs, 1))

    lines.append(_section("提示"))
    lines.append(str(mode_info.get("disclaimer") or DISCLAIMER))
    rid = record.get("record_id", "")
    lines.append(f"记录：{rid}（/看 {rid} 回看；/标记 {rid} 有用|没用 [备注]）")
    return "\n".join(lines)


def format_record_line(rec: dict) -> str:
    q = str(rec.get("question", "")).replace("\n", " ")
    if len(q) > 40:
        q = q[:40] + "…"
    tendency = rec.get("tendency") or "-"
    mark = rec.get("user_mark") or "-"
    rep = " ↻重占" if rec.get("repeated_of") else ""
    return (
        f"{rec.get('record_id')} · {rec.get('created_at', '')[5:16]} · "
        f"{rec.get('template')} · {rec.get('ben_gua')}·{rec.get('moving_line_title')}→{rec.get('change_gua')} · "
        f"倾向:{tendency} · 标记:{mark}{rep} · {q}"
    )
