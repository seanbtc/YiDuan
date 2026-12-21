"""AIService 解读层（可选；失败自动降级为模板卡）。

- 调用 `AIService` 的 `/v1/chat`（经 `AIService/client.py` 的 AIClient）。
- 输出严格 JSON 白名单校验 + 禁词/越界检查；任何不合规都回退（不展示 AI 文本）。
- 本模块只负责“解释卦象”，不提供任何交易指令。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import requests

from . import hexagram, modes

BASE_DIR = Path(__file__).resolve().parents[1]
INVESTMENT_ROOT = BASE_DIR.parent
DEFAULT_AI_CONFIG = BASE_DIR / "config" / "ai.json"

ALLOWED_TENDENCIES = ("利", "不利", "宜守", "宜进", "中性")
ALLOWED_KEYS = {
    "gua_xiang", "reading", "tendency", "key_points", "risks",
    "reflection_questions", "discipline_checks", "citations",
}
REQUIRED_KEYS = {"gua_xiang", "reading", "tendency"}
LIST_KEYS = ("key_points", "risks", "reflection_questions", "discipline_checks")

# 禁止表达：通用（结果承诺）+ 交易专属（具体指令/参数）；按模式 profile 选用
COMMON_FORBIDDEN_PATTERNS = [
    re.compile(r"(稳赚|必涨|必跌|稳赢|包赚|必胜|必定成功)"),
    re.compile(r"(保证|确保|承诺)(收益|盈利|赚钱|成功|结果|考上|录取|通过|复合|和好)"),
]
TRADE_FORBIDDEN_PATTERNS = [
    re.compile(r"(建议|立即|马上|直接|务必|果断)\s*(买入|卖出|做多|做空|开仓|平仓|加仓|减仓|抄底|追多|追空)"),
    re.compile(r"(不要|别|切勿|切忌|避免|不宜|暂勿|停止)\s*(买入|卖出|做多|做空|开仓|平仓|加仓|减仓)"),
    re.compile(r"(仓位|杠杆|止损价|止盈价|目标价|止损位|止盈位|买入价|卖出价)\s*(设|定|放|用|为|到|在|[:：])?\s*\d"),
    re.compile(r"\d+(\.\d+)?\s*(倍杠杆|成仓位|%仓位)"),
]
FORBIDDEN_PATTERNS = COMMON_FORBIDDEN_PATTERNS + TRADE_FORBIDDEN_PATTERNS  # 兼容旧引用

SYSTEM_PROMPT_BASE = """你是周易卦象解读助手（高岛易断风格）。你只做「卦象 → 参考性解释」，不替用户做决定，不是投资/法律/医疗等任何领域的专业顾问或信号源。

必须遵守的铁律：
1. 不得承诺或暗示确定结果（如稳赚、必赚、必涨、必跌、必胜、保证收益、必定成功）。
2. 不得编造《高岛易断》或《周易》原文。用户提供的「自录断辞」是唯一可引用的原文；引用必须来自用户给出的自录断辞条目，并在 citations 中原样摘录 quote。若没有自录断辞命中，必须在 reading 中说明「无自录断辞，仅按卦象象意作参考性解读」。
3. tendency 只能是：利 / 不利 / 宜守 / 宜进 / 中性 之一。
4. 「占前告」（占问者 / 准备进行 / 占问事项）与可选的「现状」（事实摘要）以及当前的「模式」是本次占问的唯一语境：不得更改占问者、事由、事项、现状或模式，不得把它扩展成别的问题，不得引入占问之外的其他事项；解读开头须先复述占前告（模式 + 占问者 + 准备进行 + 占问事项；若提供了现状，也须先如实复述现状），再解卦。
5. 现状只作处境背景：不得根据账户数字/持仓/浮盈浮亏或处境事实直接改写倾向，不得替代用户做决定或给专业领域（投资、法律、医疗等）的结论性建议。
6. 只做「卦象 → 参考性解读」，不预测具体价格、点位、日期、结果或概率；不编造客观事实。
7. 描述本卦/之卦的卦象组成时，必须严格照抄输入中给出的「上卦/下卦（八卦名/符号/自然象）」，不得改写、臆测或替换卦名。
8. 只输出 JSON（不要 Markdown 围栏或多余文字），字段严格如下，不得增删字段：
{
  "gua_xiang": "对卦象的简述（本卦/之卦/动爻的象意）",
  "reading": "针对问题的参考性解读（非投资建议）",
  "tendency": "利|不利|宜守|宜进|中性",
  "key_points": ["要点1", "要点2"],
  "risks": ["风险提醒1", "风险提醒2"],
  "reflection_questions": ["反思问题1", "反思问题2", "反思问题3"],
  "discipline_checks": ["纪律检查项1", "纪律检查项2"],
  "citations": [{"note_id": "n-xxxxxxxx", "quote": "自录断辞原文摘录"}]
}
"""
SYSTEM_PROMPT = SYSTEM_PROMPT_BASE  # 兼容旧引用

PROFILE_PROMPTS = {
    "trading": """【当前模式：交易】只围绕时机、节奏、纪律、风险与退出条件作参考解读：
- 不得输出任何具体交易指令或可执行参数：不写买入/卖出/做多/做空/开仓/平仓/加仓/减仓，不写具体仓位比例、杠杆倍数、价格/目标价/止损价/止盈价；
- 不建议追加、分散、对冲等操作；把结论落在「先想清楚自己的规则与退出条件」上；""",
    "general": """【当前模式：非交易（生活/事业/关系等）】按一般人事决疑作参考解读：
- 不写具体交易指令、仓位、杠杆、止损价等交易参数（若问题偶涉交易，按交易模式边界处理）；
- 不替用户做决定、不替代专业意见（医疗、法律、重大财务等）；不预测具体结果、时间或概率；
- 把结论落在「先想清楚自己的目标、可承受的代价、他人的边界与下一步可执行的小行动」上；""",
}


def build_system_prompt(mode_info: dict) -> str:
    profile = str(mode_info.get("profile") or "trading")
    block = PROFILE_PROMPTS.get(profile, PROFILE_PROMPTS["trading"])
    parts = [SYSTEM_PROMPT_BASE.rstrip(), "", block.rstrip()]
    guidance = str(mode_info.get("prompt_guidance") or "").strip()
    if guidance:
        parts.append(f"- 模式要点（{mode_info.get('label')}）：{guidance}")
    return "\n".join(parts)


def load_ai_config(path=None) -> dict:
    p = Path(path) if path else DEFAULT_AI_CONFIG
    cfg = json.loads(p.read_text(encoding="utf-8"))
    cfg.setdefault("enabled", True)
    cfg.setdefault("purpose", "default")
    cfg.setdefault("project", "YiDuan")
    cfg.setdefault("temperature", 0.35)
    cfg.setdefault("max_tokens", 2048)
    cfg.setdefault("timeout_seconds", 90)
    cfg.setdefault("prompt_version", "yiduan-interpret-v5")
    cfg.setdefault("endpoint_env", "YIDUAN_AISERVICE_URL")
    cfg.setdefault("default_endpoint", "http://127.0.0.1:5010")
    cfg.setdefault("provider", "aiservice")
    local = cfg.setdefault("local", {})
    local.setdefault("endpoint", "http://127.0.0.1:8080")
    local.setdefault("model", "bonsai")
    local.setdefault("max_tokens", 2048)
    local.setdefault("timeout_seconds", 300)
    local.setdefault("auto_start", True)
    local.setdefault("manage_bin", str(Path.home() / ".local" / "bin" / "localmodel"))
    return cfg


def resolve_provider(cfg: dict | None = None) -> str:
    """AI 提供方：aiservice | local（Bonsai，不调网络 API）| auto（aiservice→local 回落）。"""
    cfg = cfg or load_ai_config()
    p = str(os.getenv("YIDUAN_AI_PROVIDER") or cfg.get("provider") or "aiservice").strip().lower()
    return p if p in ("aiservice", "local", "auto") else "aiservice"


def local_health(cfg: dict | None = None, timeout: float = 2.0) -> dict:
    cfg = cfg or load_ai_config()
    local = cfg.get("local") or {}
    endpoint = str(local.get("endpoint") or "http://127.0.0.1:8080").rstrip("/")
    try:
        resp = requests.get(f"{endpoint}/health", timeout=timeout)
        ok = resp.status_code == 200
        return {"ok": ok, "running": ok, "endpoint": endpoint,
                "error": "" if ok else f"HTTP {resp.status_code}"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "running": False, "endpoint": endpoint, "error": str(exc)}


def resolve_endpoint(cfg: dict | None = None) -> str:
    cfg = cfg or load_ai_config()
    return (
        os.getenv(cfg.get("endpoint_env") or "YIDUAN_AISERVICE_URL")
        or os.getenv("AISERVICE_URL")
        or cfg.get("default_endpoint")
        or "http://127.0.0.1:5010"
    )


def health(cfg: dict | None = None, timeout: float = 3.0) -> dict:
    """检查 AIService 是否可达；返回 {ok, endpoint, error?}。"""
    import requests

    cfg = cfg or load_ai_config()
    endpoint = resolve_endpoint(cfg)
    try:
        resp = requests.get(f"{endpoint.rstrip('/')}/v1/health", timeout=timeout)
        data = resp.json() if resp.status_code == 200 else None
        ok = bool(isinstance(data, dict) and data.get("ok"))
        return {"ok": ok, "endpoint": endpoint, "status": resp.status_code,
                "error": "" if ok else str((data or {}).get("error") or f"HTTP {resp.status_code}")}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "endpoint": endpoint, "error": str(exc)}


def _default_client(cfg: dict):
    if str(INVESTMENT_ROOT) not in sys.path:
        sys.path.insert(0, str(INVESTMENT_ROOT))
    from AIService.client import AIClient  # noqa: PLC0415

    return AIClient(endpoint=resolve_endpoint(cfg), timeout=float(cfg.get("timeout_seconds") or 90))


def build_messages(question: str, template: dict, cast_result: dict, notes_hit: list[dict],
                   now_text: str, caster: str = "", intent: str = "", status: str = "",
                   mode: str = "trade", modes_cfg: dict | None = None) -> list[dict]:
    mode_info = modes.info(mode or modes.default_key(modes_cfg), modes_cfg)
    lines = []
    lines.append(f"【当前时间】{now_text}")
    lines.append(f"【模式】{mode_info['label']}（{mode_info['key']}）")
    lines.append(f"【占前告】占问者：{caster}；准备进行：{intent}")
    lines.append(f"【占问事项】{question}")
    lines.append(f"【现状】{str(status or '').strip() or '（未填写）'}")
    lines.append(f"【模板】{template.get('label', '')}（提示：{template.get('hint', '')}）")
    lines.append("【卦象】")
    from . import hexagram  # noqa: PLC0415
    ben = hexagram.hexagram_info(cast_result["ben_gua"])
    chg = hexagram.hexagram_info(cast_result["change_gua"])

    def _tri(info: dict) -> str:
        u, l = info["upper_info"], info["lower_info"]
        return (f"上卦 {u['name']}{u['symbol']}{u['nature']} / "
                f"下卦 {l['name']}{l['symbol']}{l['nature']}")

    lines.append(
        f"- 本卦：{cast_result['ben_gua']}（{_tri(ben)}）"
        f"；六爻（下→上）：{''.join('阳' if x else '阴' for x in cast_result['ben_lines'])}"
    )
    lines.append(
        f"- 动爻：{cast_result['moving_line_title']}（第{cast_result['moving_line']}爻）"
    )
    lines.append(f"- 之卦：{cast_result['change_gua']}（{_tri(chg)}）")
    lines.append(f"- 规则版本：{cast_result.get('rules_version', 'v1')}")
    lines.append("【自录断辞】")
    if notes_hit:
        for n in notes_hit:
            lines.append(f"- {n['note_id']}（{n.get('reason', '')}）原文：{n.get('text', '')}")
    else:
        lines.append("（无命中自录断辞）")
    lines.append("【输出要求】只输出符合系统提示 JSON 结构的对象；不得给具体交易指令、专业结论或结果承诺。")
    user_text = "\n".join(lines)
    return [
        {"role": "system", "content": build_system_prompt(mode_info)},
        {"role": "user", "content": user_text},
    ]


def prompt_hash(messages: list[dict]) -> str:
    blob = json.dumps(messages, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def _norm_text(s: str) -> str:
    return re.sub(r"\s+", "", str(s or ""))


def validate_output(data, notes_hit: list[dict], mode=None,
                    modes_cfg: dict | None = None) -> tuple[bool, str, dict | None]:
    """校验 AI JSON 输出；返回 (ok, error, normalized_data)。

    mode=None 视为交易模式（兼容 v1.0 调用）；非交易模式只应用通用禁词（结果承诺类）。
    """
    profile = "trading"
    if mode is not None:
        try:
            profile = str(modes.info(mode, modes_cfg).get("profile") or "trading")
        except modes.UnknownMode as exc:
            return False, str(exc), None
    patterns = COMMON_FORBIDDEN_PATTERNS + (TRADE_FORBIDDEN_PATTERNS if profile == "trading" else [])
    if not isinstance(data, dict):
        return False, "AI 输出不是 JSON 对象", None
    extra = set(data.keys()) - ALLOWED_KEYS
    if extra:
        return False, f"AI 输出含越界字段: {sorted(extra)}", None
    missing = REQUIRED_KEYS - set(data.keys())
    if missing:
        return False, f"AI 输出缺少字段: {sorted(missing)}", None
    for key in ("gua_xiang", "reading"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            return False, f"字段 {key} 需为非空字符串", None
    if len(data["gua_xiang"].strip()) > 1200:
        return False, "字段 gua_xiang 过长（≤1200 字）", None
    if len(data["reading"].strip()) > 4000:
        return False, "字段 reading 过长（≤4000 字）", None
    tendency = data.get("tendency")
    if tendency not in ALLOWED_TENDENCIES:
        return False, f"tendency 非法: {tendency!r}", None

    out = {
        "gua_xiang": data["gua_xiang"].strip(),
        "reading": data["reading"].strip(),
        "tendency": tendency,
    }
    for key in LIST_KEYS:
        val = data.get(key, [])
        if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
            return False, f"字段 {key} 需为字符串列表", None
        if len(val) > 20:
            return False, f"字段 {key} 条数过多（≤20 条）", None
        if any(len(x.strip()) > 600 for x in val):
            return False, f"字段 {key} 单条过长（≤600 字）", None
        out[key] = [x.strip() for x in val if x.strip()]

    # citations 只能引用命中的自录断辞，且 quote 必须是原文子串
    notes_by_id = {n["note_id"]: n.get("text", "") for n in notes_hit}
    raw_cites = data.get("citations", [])
    if not isinstance(raw_cites, list):
        return False, "citations 需为列表", None
    if len(raw_cites) > 10:
        return False, "citations 条数过多（≤10 条）", None
    citations = []
    for item in raw_cites:
        if not isinstance(item, dict):
            return False, "citations 元素需为对象", None
        if set(item.keys()) - {"note_id", "quote"}:
            return False, "citations 元素含越界字段", None
        nid = str(item.get("note_id") or "").strip()
        quote = str(item.get("quote") or "").strip()
        if nid not in notes_by_id:
            return False, f"citations 引用了不存在的自录断辞: {nid!r}", None
        if not quote:
            return False, "citations.quote 不能为空", None
        if _norm_text(quote) not in _norm_text(notes_by_id[nid]):
            return False, f"citations.quote 与自录断辞原文不符: {nid}", None
        citations.append({"note_id": nid, "quote": quote})
    out["citations"] = citations

    # 禁词/越界表达检查（对所有文本字段）
    joined = "\n".join(
        [out["gua_xiang"], out["reading"]]
        + [x for key in LIST_KEYS for x in out[key]]
    )
    for pat in patterns:
        m = pat.search(joined)
        if m:
            kind = "越界/交易指令表达" if profile == "trading" else "越界/承诺性表达"
            return False, f"AI 输出含{kind}: {m.group(0)!r}", None
    return True, "", out


def _ensure_local(cfg: dict) -> bool:
    local = cfg.get("local") or {}
    if local_health(cfg).get("ok"):
        return True
    if not local.get("auto_start", True):
        return False
    bin_path = str(Path(str(local.get("manage_bin") or "")).expanduser())
    if not bin_path or not Path(bin_path).exists():
        return False
    try:
        subprocess.run([bin_path, "up", "bonsai"], capture_output=True, text=True, timeout=150)
    except Exception:  # noqa: BLE001
        return False
    for _ in range(10):
        if local_health(cfg).get("ok"):
            return True
        time.sleep(1)
    return bool(local_health(cfg).get("ok"))


def _extract_json(text):
    """从模型文本中提取 JSON（去 Markdown 围栏；容忍尾逗号）。"""
    raw = str(text or "").strip()
    if not raw:
        return None
    raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
    raw = re.sub(r"\s*```$", "", raw).strip()
    try:
        return json.loads(raw)
    except ValueError:
        pass
    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end > start:
        sub = raw[start:end + 1]
        try:
            return json.loads(sub)
        except ValueError:
            fixed = re.sub(r",\s*([}\]])", r"\1", sub)
            try:
                return json.loads(fixed)
            except ValueError:
                return None
    return None


def _local_chat(messages: list[dict], cfg: dict) -> dict:
    """调用本机 Bonsai（llama-server，OpenAI 兼容；不访问网络 API）。"""
    local = cfg.get("local") or {}
    endpoint = str(local.get("endpoint") or "http://127.0.0.1:8080").rstrip("/")
    started = time.monotonic()
    try:
        if not _ensure_local(cfg):
            return {"ok": False, "error": "本地模型不可用（Bonsai 未启动）", "retryable": True}
        payload = {
            "model": local.get("model") or "bonsai",
            "messages": messages,
            "max_tokens": int(local.get("max_tokens") or 2048),
            "reasoning_effort": "none",
            "temperature": float(cfg.get("temperature", 0.35)),
        }
        resp = requests.post(f"{endpoint}/v1/chat/completions", json=payload,
                             timeout=float(local.get("timeout_seconds") or 300))
        if resp.status_code != 200:
            return {"ok": False, "error": f"本地模型 HTTP {resp.status_code}: {resp.text[:200]}",
                    "retryable": True}
        data = resp.json()
        msg = (data.get("choices") or [{}])[0].get("message") or {}
        content = str(msg.get("content") or "")
        model = str(data.get("model") or "bonsai-2-27b")
        if "/" in model or "\\" in model:
            model = "bonsai-2-27b"
        return {
            "ok": True, "json": _extract_json(content), "content": content,
            "model": model,
            "usage": data.get("usage"),
            "latency_ms": int((time.monotonic() - started) * 1000),
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"本地模型调用失败: {exc}", "retryable": True}


def _aiservice_chat(messages: list[dict], cfg: dict, client=None) -> dict:
    try:
        cli = client if client is not None else _default_client(cfg)
        started = time.monotonic()
        resp = cli.chat(
            messages,
            purpose=cfg.get("purpose", "default"),
            project=cfg.get("project", "YiDuan"),
            temperature=cfg.get("temperature", 0.35),
            max_tokens=cfg.get("max_tokens", 2048),
            json_mode=True,
        )
        elapsed = int((time.monotonic() - started) * 1000)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"AI 服务不可达: {exc}", "retryable": True}
    if not isinstance(resp, dict) or not resp.get("ok"):
        err = resp.get("error") if isinstance(resp, dict) else "响应格式错误"
        return {"ok": False, "error": str(err),
                "raw": (resp.get("content") if isinstance(resp, dict) else None)}
    return {
        "ok": True, "json": resp.get("json"), "content": resp.get("content"),
        "model": resp.get("model"), "usage": resp.get("usage"),
        "latency_ms": resp.get("latency_ms") or elapsed,
    }


def interpret(question: str, template: dict, cast_result: dict, notes_hit: list[dict],
              client=None, ai_config: dict | None = None, now_text: str = "",
              caster: str = "", intent: str = "", provider: str | None = None,
              status: str = "", mode: str = "trade", modes_cfg: dict | None = None) -> dict:
    """解读卦象（aiservice / local / auto）。永不抛异常：失败返回 status != ok。"""
    cfg = ai_config or load_ai_config()
    from .notes import now_iso  # noqa: PLC0415

    now_text = now_text or now_iso()
    messages = build_messages(question, template, cast_result, notes_hit, now_text,
                              caster=caster, intent=intent, status=status,
                              mode=mode, modes_cfg=modes_cfg)
    phash = prompt_hash(messages)
    meta = {"model": None, "usage": None, "latency_ms": None, "prompt_hash": phash}

    prov = str(provider or resolve_provider(cfg)).strip().lower()
    if prov == "local":
        resp = _local_chat(messages, cfg)
    elif prov == "auto":
        resp = _aiservice_chat(messages, cfg, client)
        if not resp.get("ok") or resp.get("json") is None:
            local_resp = _local_chat(messages, cfg)
            if local_resp.get("ok") and local_resp.get("json") is not None:
                resp = local_resp
    else:
        resp = _aiservice_chat(messages, cfg, client)

    if not resp.get("ok"):
        return {"status": "unavailable", "data": None, "error": str(resp.get("error") or "AI 不可用"),
                "raw": resp.get("content"), **meta}

    meta.update({
        "model": resp.get("model"),
        "usage": resp.get("usage"),
        "latency_ms": resp.get("latency_ms"),
    })
    data = resp.get("json")
    raw = resp.get("content")
    if data is None:
        return {"status": "invalid", "data": None, "error": "AI 响应缺少 JSON 字段",
                "raw": raw, **meta}
    ok, err, normalized = validate_output(data, notes_hit, mode=mode, modes_cfg=modes_cfg)
    if not ok:
        return {"status": "rejected", "data": None, "error": err, "raw": raw, **meta}
    return {"status": "ok", "data": normalized, "error": "", "raw": raw, **meta}
