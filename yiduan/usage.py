"""用占规范（高岛流）：占前告、时间/次数限制、一事一占、初筮不再占。

规则冻结在 ``config/usage_rules.v1.json``；任何拒绝都会抛出 ``CastRefused``（带可读原因）。
时间一律按北京时间（UTC+8）。
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import hexagram, modes

BJT = timezone(timedelta(hours=8))
BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_RULES_PATH = BASE_DIR / "config" / "usage_rules.v1.json"

_LABEL_MAP = {
    "模式": "mode", "占问模式": "mode", "类别": "mode", "类型": "mode",
    "占问者": "caster", "占者": "caster", "问卦人": "caster", "占卦人": "caster",
    "准备进行": "intent", "准备": "intent", "事由": "intent", "将要进行": "intent", "行动": "intent",
    "占问事项": "matter", "占问": "matter", "所问事项": "matter", "所问": "matter",
    "事项": "matter", "问题": "matter",
    "现状": "status", "当前状态": "status", "当前情况": "status", "处境": "status",
    "模板": "template",
}
_LABEL_RE = re.compile(
    r"^(" + "|".join(sorted(_LABEL_MAP, key=len, reverse=True)) + r")\s*[:：]\s*(.+)$"
)


class CastRefused(ValueError):
    """按用占规范拒绝起卦（继承 ValueError，便于 CLI 统一捕获）。"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def load_rules(path=None) -> dict:
    p = Path(path) if path else DEFAULT_RULES_PATH
    data = json.loads(p.read_text(encoding="utf-8"))
    validate_rules(data)
    return data


def rules_sha256(rules: dict) -> str:
    blob = json.dumps(rules, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def validate_rules(rules: dict) -> None:
    if not isinstance(rules, dict) or rules.get("version") != "v1":
        raise ValueError("用占规范版本需为 v1")
    pre = rules.get("preamble") or {}
    labels = pre.get("labels") or {}
    for key in ("mode", "caster", "intent", "matter", "status"):
        if not labels.get(key):
            raise ValueError(f"preamble.labels 缺少 {key}")
    t = rules.get("time") or {}
    for key in ("daily_max", "weekly_max", "monthly_max"):
        val = t.get(key)
        if not isinstance(val, int) or val < 0:
            raise ValueError(f"time.{key} 需为非负整数")
    cooldown = t.get("same_matter_cooldown_days", 0)
    if cooldown is not None and not isinstance(cooldown, (int, float)):
        raise ValueError("time.same_matter_cooldown_days 需为数字或 null")


def _to_bjt(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=BJT)
    return dt.astimezone(BJT)


def now_bjt() -> datetime:
    """当前北京时间（测试可 monkeypatch）。"""
    return datetime.now(BJT)


def parse_dt(value) -> datetime:
    dt = datetime.fromisoformat(str(value))
    return _to_bjt(dt)


def format_preamble(rules: dict, caster: str, intent: str, matter: str, status: str = "",
                    mode_label: str = "") -> str:
    pre = rules.get("preamble") or {}
    status = str(status or "").strip()
    if status:
        tpl = pre.get("status_format") or (pre.get("format") or "占问者：{caster}；准备进行：{intent}；占问事项：{matter}") + "；现状：{status}"
        text = tpl.format(caster=caster, intent=intent, matter=matter, status=status)
    else:
        tpl = pre.get("format") or "占问者：{caster}；准备进行：{intent}；占问事项：{matter}"
        text = tpl.format(caster=caster, intent=intent, matter=matter)
    mode_label = str(mode_label or "").strip()
    if mode_label:
        label = (pre.get("labels") or {}).get("mode") or "模式"
        return f"{label}：{mode_label}；{text}"
    return text


def parse_preamble(text: str) -> dict | None:
    """解析占前告（多行或分号分隔，标签：占问者 / 准备进行 / 占问事项 / 可选模板）。

    未识别到任何标签返回 None；识别到部分标签返回已填字段（由调用方提示缺项）。
    """
    fields: dict[str, str] = {}
    for seg in re.split(r"[\n\r;；]+", str(text or "")):
        seg = seg.strip()
        if not seg:
            continue
        m = _LABEL_RE.match(seg)
        if m:
            key = _LABEL_MAP[m.group(1)]
            fields[key] = m.group(2).strip()
    return fields or None


def parse_pipe_fields(arg: str) -> list[str]:
    """解析「占问者 | 准备进行 | 占问事项」形式（支持全角｜）。"""
    return [x.strip() for x in re.split(r"[|｜]", str(arg or ""))]


def validate_fields(rules: dict, caster: str, intent: str, matter: str, status: str = "",
                    mode: str = "") -> None:
    if str(mode or "").strip():
        try:
            modes.resolve(mode)
        except modes.UnknownMode as exc:
            raise CastRefused("unknown_mode", str(exc)) from exc
    pre = rules.get("preamble") or {}
    mins = pre.get("min_lengths") or {}
    maxs = pre.get("max_lengths") or {}
    labels = pre.get("labels") or {}
    values = {"caster": str(caster or "").strip(), "intent": str(intent or "").strip(),
              "matter": str(matter or "").strip(), "status": str(status or "").strip()}
    for key in ("caster", "intent", "matter"):
        if not values[key]:
            raise CastRefused("preamble_missing",
                              f"占前告不完整：必须填写「{labels.get(key, key)}」。")
        if len(values[key]) < int(mins.get(key, 1)):
            raise CastRefused("preamble_short",
                              f"「{labels.get(key, key)}」太短，请写清楚。")
        if len(values[key]) > int(maxs.get(key, 9999)):
            raise CastRefused("preamble_long",
                              f"「{labels.get(key, key)}」过长（≤{maxs.get(key)} 字），请精简。")
    if values["status"] and len(values["status"]) > int(maxs.get("status", 120)):
        raise CastRefused("preamble_long",
                          f"「{labels.get('status', '现状')}」过长（≤{maxs.get('status', 120)} 字），请精简为事实摘要。")
    combined = " ".join(v for v in values.values() if v).lower()
    for word in rules.get("banned_topics") or []:
        if str(word).lower() in combined:
            raise CastRefused("banned_topic",
                              f"含「{word}」：属戏占/不义/非正之事，按「不诚不占、不疑不占、不义不占」不予起卦。")
    max_q = int((rules.get("one_matter") or {}).get("max_question_marks", 1))
    qmarks = sum(values["matter"].count(ch) for ch in ("?", "？"))
    if qmarks > max_q:
        raise CastRefused("one_matter",
                          "一事一占：一次只问一件事（检测到多个问句），请合并为一个明确问题。")


def _in_quiet_hours(now: datetime, quiet) -> bool:
    if not quiet or len(quiet) != 2:
        return False
    start, end = int(quiet[0]), int(quiet[1])
    h = now.hour
    if start == end:
        return False
    if start > end:
        return h >= start or h < end
    return start <= h < end


def _next_allowed_day(now: datetime) -> datetime:
    return (now + timedelta(days=1)).replace(hour=1, minute=0, second=0, microsecond=0)


def _next_week_start(now: datetime) -> datetime:
    days = 7 - now.weekday()
    return (now + timedelta(days=days)).replace(hour=1, minute=0, second=0, microsecond=0)


def _next_month_start(now: datetime) -> datetime:
    year, month = now.year, now.month
    if month == 12:
        year, month = year + 1, 1
    else:
        month += 1
    return datetime(year, month, 1, 1, 0, 0, tzinfo=BJT)


def limits_status(store, rules: dict, now: datetime | None = None) -> dict:
    now = _to_bjt(now) if now else now_bjt()
    t = rules.get("time") or {}
    records = store.all()
    day_n = week_n = month_n = 0
    today = now.date()
    week = now.isocalendar()[:2]
    month = (now.year, now.month)
    for r in records:
        try:
            dt = parse_dt(r.get("created_at"))
        except (ValueError, TypeError):
            continue
        if dt.date() == today:
            day_n += 1
        if dt.isocalendar()[:2] == week:
            week_n += 1
        if (dt.year, dt.month) == month:
            month_n += 1
    return {
        "day": day_n, "day_max": int(t.get("daily_max", 1)),
        "week": week_n, "week_max": int(t.get("weekly_max", 3)),
        "month": month_n, "month_max": int(t.get("monthly_max", 10)),
    }


def check_allowed(store, rules: dict, caster: str, intent: str, matter: str,
                  now: datetime | None = None, status: str = "", mode: str = "") -> None:
    """按用占规范检查；不通过抛 CastRefused。"""
    now = _to_bjt(now) if now else now_bjt()
    validate_fields(rules, caster, intent, matter, status=status, mode=mode)
    t = rules.get("time") or {}

    if _in_quiet_hours(now, t.get("quiet_hours")):
        start, end = t.get("quiet_hours")
        raise CastRefused(
            "quiet_hours",
            f"子时不占（{int(start):02d}:00–{int(end):02d}:00，北京时间）；请 {int(end):02d}:00 后再占。",
        )

    # 初筮告，再三渎，渎则不告：同一占问事项不再重占
    cooldown = t.get("same_matter_cooldown_days", 0)
    if cooldown is not None and cooldown >= 0:
        norm = hexagram.normalize_question(matter)
        records = store.all()
        for r in reversed(records):
            r_norm = r.get("question_norm") or hexagram.normalize_question(r.get("question", ""))
            if r_norm != norm:
                continue
            if cooldown == 0:
                raise CastRefused(
                    "same_matter",
                    f"初筮告，再三渎，渎则不告：此占问事项已于 {str(r.get('created_at', ''))[:16]} 占过"
                    f"（记录 {r.get('record_id')}），不再重占。",
                )
            try:
                dt = parse_dt(r.get("created_at"))
            except (ValueError, TypeError):
                dt = None
            if dt is not None and (now - dt) <= timedelta(days=float(cooldown)):
                raise CastRefused(
                    "same_matter",
                    f"初筮告，再三渎，渎则不告：此占问事项 {int(cooldown)} 天内已占过"
                    f"（{str(r.get('created_at', ''))[:16]}，记录 {r.get('record_id')}），不再重占。",
                )

    status = limits_status(store, rules, now)
    if status["day"] >= status["day_max"]:
        nxt = _next_allowed_day(now)
        raise CastRefused(
            "daily_limit",
            f"今日已占 {status['day']} 卦（每日上限 {status['day_max']} 卦）；请 {nxt:%m-%d %H:%M} 后再占。",
        )
    if status["week"] >= status["week_max"]:
        nxt = _next_week_start(now)
        raise CastRefused(
            "weekly_limit",
            f"本周已占 {status['week']} 卦（每周上限 {status['week_max']} 卦）；请 {nxt:%m-%d %H:%M} 后再占。",
        )
    if status["month"] >= status["month_max"]:
        nxt = _next_month_start(now)
        raise CastRefused(
            "monthly_limit",
            f"本月已占 {status['month']} 卦（每月上限 {status['month_max']} 卦）；请 {nxt:%m-%d %H:%M} 后再占。",
        )


def format_rules(rules: dict, status: dict | None = None) -> str:
    t = rules.get("time") or {}
    labels = (rules.get("preamble") or {}).get("labels") or {}
    qh = t.get("quiet_hours")
    quiet = f"{int(qh[0]):02d}:00–{int(qh[1]):02d}:00" if qh else "关闭"
    lines = [
        f"【YiDuan · 用占规范 {rules.get('version')}】{rules.get('name', '')}",
        f"占前告（现状可选）：{labels.get('caster', '占问者')}：…；{labels.get('intent', '准备进行')}：…；"
        f"{labels.get('matter', '占问事项')}：…；{labels.get('status', '现状')}：…（事实摘要，≤120 字）",
        "原则：至诚 · 不疑不占 · 不义不占 · 一事一占 · 初筮告（同一事项不重占）",
        f"模式：{modes.list_text()}",
        f"次数：每日 {t.get('daily_max')} 卦 · 每周 {t.get('weekly_max')} 卦 · 每月 {t.get('monthly_max')} 卦（北京时间）",
        f"时辰：子时不占（{quiet}）",
        f"确认：发送占前告后需回复「确认」起卦（{t.get('confirm_ttl_minutes', 10)} 分钟内有效）",
    ]
    if status:
        lines.append(
            f"当前：今日 {status['day']}/{status['day_max']} · 本周 {status['week']}/{status['week_max']} · "
            f"本月 {status['month']}/{status['month_max']}"
        )
    return "\n".join(lines)
