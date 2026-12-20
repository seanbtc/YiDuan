"""复盘：仅做描述性统计（不计算胜率/准确率，不做预测结论）。"""
from __future__ import annotations

from collections import Counter


def build_review(store, since_days: float | None = None) -> dict:
    records = store.all(since_days=since_days)
    total = len(records)
    templates = Counter(r.get("template") or "-" for r in records)
    tendencies = Counter(
        (r.get("tendency") if r.get("ai_status") == "ok" and r.get("tendency") else "未解读")
        for r in records
    )
    ai_status = Counter(r.get("ai_status") or "-" for r in records)
    helpful = Counter(r.get("user_mark") or "未标记" for r in records)
    ben_gua = Counter(r.get("ben_gua") or "-" for r in records)
    repeated = sum(1 for r in records if r.get("repeated_of"))
    notes_hit = sum(1 for r in records if r.get("notes_hit"))
    return {
        "since_days": since_days,
        "total": total,
        "by_template": dict(templates),
        "by_tendency": dict(tendencies),
        "by_ai_status": dict(ai_status),
        "by_helpful": dict(helpful),
        "top_ben_gua": ben_gua.most_common(5),
        "repeated": repeated,
        "notes_hit": notes_hit,
    }


def format_review(data: dict) -> str:
    scope = "全部" if data.get("since_days") is None else f"最近 {data['since_days']} 天"
    lines = [f"【YiDuan · 复盘】范围：{scope} · 共 {data.get('total', 0)} 条"]
    if not data.get("total"):
        lines.append("（暂无记录）")
        return "\n".join(lines)

    def _fmt(counter: dict) -> str:
        return "、".join(f"{k}:{v}" for k, v in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))) or "-"

    lines.append(f"模板分布：{_fmt(data.get('by_template') or {})}")
    lines.append(f"倾向分布：{_fmt(data.get('by_tendency') or {})}")
    lines.append(f"AI 状态：{_fmt(data.get('by_ai_status') or {})}")
    lines.append(f"自评标记：{_fmt(data.get('by_helpful') or {})}")
    top = data.get("top_ben_gua") or []
    lines.append("常见本卦：" + ("、".join(f"{n}({c})" for n, c in top) or "-"))
    lines.append(f"重占记录：{data.get('repeated', 0)} 条 · 命中自录断辞：{data.get('notes_hit', 0)} 条")
    lines.append("说明：以上仅为描述统计，不构成预测能力/收益结论。")
    return "\n".join(lines)
