"""占前告「本地预审 / 语句整理」（可选；用本机 Bonsai，不访问网络 API）。

职责：
1) 把口语化提问整理成占前告三要素（占问者 / 准备进行 / 占问事项）；
2) 按高岛流用占规则做软审核（多问句 / 预测价格涨跌 / 引导性 / 缺要素等）；
3) **只产出草稿**，必须由用户核对并回复「确认」后才起卦；确定性规则校验（usage.py）仍是权威。

注意：本地模型可能改写措辞或判断失误；草稿必须展示给用户确认，不自动起卦。
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import ai, modes, usage

BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_AI_CONFIG = BASE_DIR / "config" / "ai.json"

def build_precheck_prompt(modes_cfg: dict | None = None) -> str:
    cfg = modes_cfg or modes.load()
    mode_lines = "；".join(
        f"{info['label']}（{info['desc']}）" for info in cfg["modes"].values()
    )
    default_label = cfg["modes"][cfg["default"]]["label"]
    return f"""你是 YiDuan（高岛流略筮法）的占前告整理助手。把用户的口语整理成「占前告」要素：
- mode 模式：从下列模式中选最贴近的一个，只填模式名：{mode_lines}。无法判断或用户没提就留空字符串（程序默认{default_label}）。
- caster 占问者：真实姓名/称呼；用户没说就留空字符串，不得编造。
- intent 准备进行：只写动作+对象+量级/条件，≤120字；不得编造用户未提到的行动；不要把持仓/盈亏/行情/处境写进 intent。
- matter 占问事项：只写一个可执行决断的疑问句，≤300字，如「现在追多是否合宜？」；不得预测具体价格/点位/涨跌，不得带引导性预设；不要把现状写进 matter。
- status 现状：可选；单独摘录用户提到的客观事实（交易类：持仓方向/仓位轻重/浮盈浮亏/是否破规则/系统信号；其他类：与所问之事相关的客观处境），≤120字；没说就留空字符串，不得编造；不得写目标、杠杆倍数、操作建议。
同时按规则检查并列出 issues（字符串数组，可为空）：缺要素/多问句/预测价格涨跌/引导性/戏占不义等。
只输出 JSON：{{"mode":"","caster":"","intent":"","matter":"","status":"","issues":[],"note":"一句话说明改了什么"}}，不要 Markdown 围栏、不要其他文字。"""


_PREDICTION_PATTERNS = [
    (re.compile(r"(会|能|将|要)(涨|跌)"), "含涨跌预测"),
    (re.compile(r"(涨|跌)到\s*\d|目标价|止盈价|止损价\s*\d|到多少|几个点|翻倍|翻几倍|\d+\s*万"), "含具体价位/幅度预测"),
    (re.compile(r"(明天|下周|下月|今天|本周|本月)(会|能|涨|跌)"), "含短期涨跌预测"),
]
_LEADING_PATTERNS = [
    (re.compile(r"是不是该|肯定|一定|稳赚|必涨|必跌|帮我确认|让我安心"), "带引导性/求安心"),
    (re.compile(r"^(要不要|该不该)?\s*直接\s*(买|卖|开仓|加仓|减仓|梭哈)"), "带预设动作"),
]
_PREDICTION_MULTI_RE = re.compile(r"[?？]")
MAX_Q_MARKS = 1


def lint_text(text: str, banned_topics: list[str] | None = None) -> list[str]:
    """确定性软预审（不依赖模型）：返回提示列表（不是拒绝理由）。"""
    raw = str(text or "").strip()
    issues: list[str] = []
    for pat, label in _PREDICTION_PATTERNS:
        if pat.search(raw):
            issues.append(f"规则预审：{label}——卦断「人事之宜否」，不宜问具体涨跌/点位")
            break
    for pat, label in _LEADING_PATTERNS:
        if pat.search(raw):
            issues.append(f"规则预审：{label}——建议改为中性问法（如「现在…是否合宜？」）")
            break
    qmarks = len(_PREDICTION_MULTI_RE.findall(raw))
    if qmarks > MAX_Q_MARKS:
        issues.append("规则预审：含多个问句——一事一占，请只保留一个决定")
    for word in banned_topics or []:
        if str(word) and str(word).lower() in raw.lower():
            issues.append(f"规则预审：含「{word}」——属戏占/不义/非正之事")
    return issues


def _strip_label(value: str, labels: list[str]) -> str:
    v = str(value or "").strip()
    for lab in labels:
        v = re.sub(rf"^{re.escape(lab)}\s*[:：]\s*", "", v).strip()
    return v


def _banned_topics(settings=None) -> list[str]:
    try:
        path = getattr(settings, "usage_rules_path", None) if settings is not None else None
        return list(usage.load_rules(path).get("banned_topics") or [])
    except Exception:  # noqa: BLE001
        try:
            return list(usage.load_rules().get("banned_topics") or [])
        except Exception:  # noqa: BLE001
            return []


def _local_only_cfg(cfg: dict | None = None) -> dict:
    cfg = dict(cfg or ai.load_ai_config())
    local = dict(cfg.get("local") or {})
    local.setdefault("max_tokens", 700)
    local.setdefault("timeout_seconds", 240)
    cfg["local"] = local
    return cfg


def pre_review(text: str, caster_default: str = "", settings=None, cfg: dict | None = None,
               local_chat=None, modes_rules: dict | None = None) -> dict:
    """用本地模型整理占前告草稿（不调网络 API）。

    返回：
    {"status": "ok"|"incomplete"|"unavailable"|"invalid",
     "draft": {"caster","intent","matter"}, "issues": [...], "note": str,
     "error": str, "latency_ms": int|None, "model": str|None}
    """
    raw = str(text or "").strip()
    if not raw:
        return {"status": "invalid", "draft": {}, "issues": [], "note": "",
                "error": "问题为空", "latency_ms": None, "model": None}
    cfg = _local_only_cfg(cfg or (ai.load_ai_config(settings.ai_config_path) if settings else None))
    mcfg = modes_rules or modes.load()
    banned = _banned_topics(settings)
    issues = lint_text(raw, banned)
    # 三不占：原始输入命中戏占/不义关键词时直接拒绝（不让模型改写后绕过）
    hit = next((w for w in banned if str(w) and str(w).lower() in raw.lower()), None)
    if hit:
        return {"status": "refused", "draft": {}, "issues": issues, "note": "",
                "error": f"含「{hit}」：属戏占/不义/非正之事，按「不诚不占、不疑不占、不义不占」不予起卦。",
                "latency_ms": None, "model": None}
    messages = [
        {"role": "system", "content": build_precheck_prompt(mcfg)},
        {"role": "user", "content": raw},
    ]
    chat = local_chat or ai._local_chat  # noqa: SLF001
    resp = chat(messages, cfg)
    if not resp.get("ok"):
        return {"status": "unavailable", "draft": {}, "issues": issues, "note": "",
                "error": str(resp.get("error") or "本地模型不可用"),
                "latency_ms": resp.get("latency_ms"), "model": resp.get("model")}
    data = resp.get("json")
    if not isinstance(data, dict):
        return {"status": "invalid", "draft": {}, "issues": issues, "note": "",
                "error": "本地模型输出不是 JSON", "latency_ms": resp.get("latency_ms"),
                "model": resp.get("model")}
    raw_mode = _strip_label(data.get("mode") or "", ["模式", "占问模式", "类别", "类型"])
    try:
        mode_key = modes.resolve(raw_mode, mcfg) if raw_mode else modes.default_key(mcfg)
    except modes.UnknownMode:
        mode_key = modes.default_key(mcfg)
    draft = {
        "mode": mode_key,
        "caster": _strip_label(data.get("caster") or "", ["占问者", "占者", "问卦人"]) or str(caster_default or "").strip(),
        "intent": _strip_label(data.get("intent") or "", ["准备进行", "准备", "事由", "行动"]),
        "matter": _strip_label(data.get("matter") or "", ["占问事项", "占问", "所问事项", "所问", "问题", "事项"]),
        "status": _strip_label(data.get("status") or "", ["现状", "当前状态", "当前情况", "处境"]),
    }
    if len(draft["status"]) > 120:
        draft["status"] = draft["status"][:120].rstrip()
    model_issues = data.get("issues") if isinstance(data.get("issues"), list) else []
    all_issues = issues + [f"模型预审：{str(x).strip()}" for x in model_issues if str(x).strip()]
    note = str(data.get("note") or "").strip()
    status = "ok" if draft["intent"] and draft["matter"] and draft["caster"] else "incomplete"
    return {"status": status, "draft": draft, "issues": all_issues, "note": note,
            "error": "" if status == "ok" else "占前告要素不完整（需占问者/准备进行/占问事项）",
            "latency_ms": resp.get("latency_ms"), "model": resp.get("model")}


def enabled(settings=None) -> bool:
    raw = os.getenv("YIDUAN_PRE_REVIEW")
    if raw is not None:
        return str(raw).strip().lower() not in ("0", "false", "no", "off")
    if settings is not None and hasattr(settings, "pre_review_enabled"):
        return bool(settings.pre_review_enabled)
    return True
