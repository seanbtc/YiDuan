from __future__ import annotations

from conftest import FakeAIClient, ai_ok_response, valid_ai_data

from yiduan import ai, casting


def _cast():
    return casting.cast(left_counts=[1, 1, 5])  # 乾为天 九五 → 火天大有


def _notes():
    return [{"note_id": "n-abc12345", "text": "九五：飞龙在天，利见大人。高位宜守。",
             "reason": "本卦动爻", "ben_gua": "乾为天", "moving_line": 5, "tags": []}]


def _messages():
    return [{"role": "system", "content": "sys"}, {"role": "user", "content": "user"}]


# ---- validate_output ----

def test_validate_ok_and_citations():
    data = valid_ai_data(citations=[{"note_id": "n-abc12345", "quote": "九五：飞龙在天，利见大人。"}])
    ok, err, out = ai.validate_output(data, _notes())
    assert ok, err
    assert out["tendency"] == "宜守"
    assert out["citations"][0]["note_id"] == "n-abc12345"


def test_validate_rejects_extra_field():
    ok, err, _ = ai.validate_output(valid_ai_data(action="buy"), _notes())
    assert not ok and "越界字段" in err


def test_validate_rejects_bad_tendency():
    ok, err, _ = ai.validate_output(valid_ai_data(tendency="看多"), _notes())
    assert not ok and "tendency" in err


def test_validate_rejects_missing_reading():
    data = valid_ai_data()
    data.pop("reading")
    ok, err, _ = ai.validate_output(data, _notes())
    assert not ok and "缺少字段" in err


def test_validate_rejects_fabricated_citation():
    ok, err, _ = ai.validate_output(
        valid_ai_data(citations=[{"note_id": "n-not-exist", "quote": "x"}]), _notes())
    assert not ok and "不存在" in err
    ok2, err2, _ = ai.validate_output(
        valid_ai_data(citations=[{"note_id": "n-abc12345", "quote": "编造的原文"}]), _notes())
    assert not ok2 and "不符" in err2


def test_validate_rejects_oversized_output():
    ok, err, _ = ai.validate_output(valid_ai_data(reading="字" * 4001), _notes())
    assert not ok and "过长" in err
    ok2, err2, _ = ai.validate_output(valid_ai_data(key_points=["x"] * 21), _notes())
    assert not ok2 and "条数过多" in err2
    ok3, err3, _ = ai.validate_output(valid_ai_data(risks=["字" * 601]), _notes())
    assert not ok3 and "单条过长" in err3
    ok4, err4, _ = ai.validate_output(valid_ai_data(gua_xiang="字" * 1201), _notes())
    assert not ok4 and "过长" in err4


def test_validate_rejects_trading_instructions():
    for text in ("建议买入", "立即开仓", "仓位 30%", "3倍杠杆", "目标价 100000", "稳赚", "保证收益"):
        data = valid_ai_data(reading=text)
        ok, err, _ = ai.validate_output(data, _notes())
        assert not ok, f"应拒绝: {text}"
    # 非指令性讨论不应误杀
    ok, err, _ = ai.validate_output(valid_ai_data(reading="你问是否应该开仓，卦象提示先守。"), _notes())
    assert ok, err


# ---- aiservice interpret ----

def test_interpret_ok_and_messages():
    cli = FakeAIClient(ai_ok_response(citations=[{"note_id": "n-abc12345", "quote": "九五：飞龙在天"}]))
    res = ai.interpret("现在追多合适吗？", {"label": "开仓时机", "hint": "h"}, _cast(), _notes(),
                       client=cli, ai_config=ai.load_ai_config())
    assert res["status"] == "ok" and res["data"]["tendency"] == "宜守"
    assert res["model"] == "fake-model" and res["usage"]["completion_tokens"] == 20
    assert len(res["prompt_hash"]) == 16
    call = cli.calls[0]
    assert call["kwargs"]["purpose"] == "default" and call["kwargs"]["project"] == "YiDuan"
    assert call["kwargs"]["json_mode"] is True
    user_msg = call["messages"][1]["content"]
    assert "现在追多合适吗？" in user_msg and "乾为天" in user_msg and "n-abc12345" in user_msg


def test_interpret_unavailable_and_exception():
    cli = FakeAIClient({"ok": False, "error": "HTTP 500"})
    res = ai.interpret("q", {}, _cast(), [], client=cli, ai_config=ai.load_ai_config())
    assert res["status"] == "unavailable" and "HTTP 500" in res["error"]
    cli2 = FakeAIClient(exc=RuntimeError("boom"))
    res2 = ai.interpret("q", {}, _cast(), [], client=cli2, ai_config=ai.load_ai_config())
    assert res2["status"] == "unavailable" and "boom" in res2["error"]


def test_interpret_invalid_and_rejected():
    cli = FakeAIClient({"ok": True, "json": None, "content": "not json", "model": "m"})
    res = ai.interpret("q", {}, _cast(), [], client=cli, ai_config=ai.load_ai_config())
    assert res["status"] == "invalid"
    cli2 = FakeAIClient(ai_ok_response(reading="建议买入"))
    res2 = ai.interpret("q", {}, _cast(), [], client=cli2, ai_config=ai.load_ai_config())
    assert res2["status"] == "rejected"


# ---- prompt ----

def test_build_messages_no_notes_declared():
    msgs = ai.build_messages("问题", {"label": "x", "hint": "y"}, _cast(), [], "2026-12-20T10:00:00+08:00")
    assert "（无命中自录断辞）" in msgs[1]["content"]
    assert "不得编造" in msgs[0]["content"]


def test_build_messages_preamble_context():
    msgs = ai.build_messages("现在追多合适吗？", {"label": "开仓时机", "hint": "h"}, _cast(), [],
                             "2026-12-20T10:00:00+08:00", caster="项咏", intent="加仓 BTC 多单")
    user = msgs[1]["content"]
    assert "【占前告】占问者：项咏；准备进行：加仓 BTC 多单" in user
    assert "【占问事项】现在追多合适吗？" in user
    assert "占前告" in msgs[0]["content"] and "复述占前告" in msgs[0]["content"]
    # interpret 透传
    cli = FakeAIClient(ai_ok_response())
    res = ai.interpret("现在追多合适吗？", {"label": "x"}, _cast(), [], client=cli,
                       ai_config=ai.load_ai_config(), caster="项咏", intent="加仓 BTC 多单")
    assert res["status"] == "ok"
    assert "占问者：项咏" in cli.calls[0]["messages"][1]["content"]


def test_build_messages_includes_trigrams():
    msgs = ai.build_messages("现在追多合适吗？", {"label": "x", "hint": "y"}, _cast(), [],
                             "2026-12-21T10:00:00+08:00", caster="项咏", intent="加仓")
    user = msgs[1]["content"]
    assert "上卦 乾☰天 / 下卦 乾☰天" in user
    assert "之卦：火天大有（上卦 离☲火 / 下卦 乾☰天）" in user


def test_build_messages_with_status():
    msgs = ai.build_messages("现在追多合适吗？", {"label": "x", "hint": "y"}, _cast(), [],
                             "2026-12-21T10:00:00+08:00", caster="项咏", intent="加仓",
                             status="持有 BTC 多单、浮盈中、未破规则")
    assert "【现状】持有 BTC 多单、浮盈中、未破规则" in msgs[1]["content"]
    assert "现状" in msgs[0]["content"] and "不得根据账户数字" in msgs[0]["content"]


# ---- local provider / precheck helpers ----

def test_extract_json_plain_fence_and_trailing_comma():
    assert ai._extract_json('{"a": 1}') == {"a": 1}
    assert ai._extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert ai._extract_json('前言\n{"a": 1,}\n后记') == {"a": 1}
    assert ai._extract_json("not json") is None
    assert ai._extract_json("") is None


def test_resolve_provider(monkeypatch):
    cfg = ai.load_ai_config()
    monkeypatch.delenv("YIDUAN_AI_PROVIDER", raising=False)
    assert ai.resolve_provider(cfg) == "aiservice"
    monkeypatch.setenv("YIDUAN_AI_PROVIDER", "local")
    assert ai.resolve_provider(cfg) == "local"
    monkeypatch.setenv("YIDUAN_AI_PROVIDER", "AUTO")
    assert ai.resolve_provider(cfg) == "auto"
    monkeypatch.setenv("YIDUAN_AI_PROVIDER", "weird")
    assert ai.resolve_provider(cfg) == "aiservice"


def test_interpret_local_provider(monkeypatch):
    calls = []

    def fake_local(messages, cfg):
        calls.append(messages)
        return {"ok": True, "json": valid_ai_data(), "content": "{}",
                "model": "bonsai-2-27b", "usage": {"completion_tokens": 10}, "latency_ms": 5000}

    monkeypatch.setattr(ai, "_local_chat", fake_local)
    res = ai.interpret("现在追多合适吗？", {"label": "x"}, _cast(), [], client=None,
                       ai_config=ai.load_ai_config(), caster="项咏", intent="加仓 BTC 多单",
                       provider="local")
    assert res["status"] == "ok" and res["model"] == "bonsai-2-27b"
    assert res["latency_ms"] == 5000 and len(calls) == 1


def test_interpret_auto_falls_back_to_local(monkeypatch):
    monkeypatch.setattr(ai, "_aiservice_chat", lambda messages, cfg, client=None: {
        "ok": False, "error": "AIService 不可达"})
    monkeypatch.setattr(ai, "_local_chat", lambda messages, cfg: {
        "ok": True, "json": valid_ai_data(), "content": "{}", "model": "bonsai-2-27b",
        "usage": None, "latency_ms": 7000})
    res = ai.interpret("q", {}, _cast(), [], ai_config=ai.load_ai_config(), provider="auto")
    assert res["status"] == "ok" and res["model"] == "bonsai-2-27b"


def test_interpret_local_invalid_json_falls_back_status(monkeypatch):
    monkeypatch.setattr(ai, "_local_chat", lambda messages, cfg: {
        "ok": True, "json": None, "content": "not json", "model": "bonsai", "usage": None,
        "latency_ms": 100})
    res = ai.interpret("q", {}, _cast(), [], ai_config=ai.load_ai_config(), provider="local")
    assert res["status"] == "invalid"


def test_interpret_local_rejected_forbidden(monkeypatch):
    monkeypatch.setattr(ai, "_local_chat", lambda messages, cfg: {
        "ok": True, "json": valid_ai_data(reading="建议买入"), "content": "{}",
        "model": "bonsai", "usage": None, "latency_ms": 100})
    res = ai.interpret("q", {}, _cast(), [], ai_config=ai.load_ai_config(), provider="local")
    assert res["status"] == "rejected"


def test_local_chat_unavailable_when_not_running(monkeypatch):
    monkeypatch.setattr(ai, "local_health", lambda cfg=None, timeout=2.0: {"ok": False})
    cfg = ai.load_ai_config()
    cfg["local"]["auto_start"] = False
    resp = ai._local_chat(_messages(), cfg)
    assert resp["ok"] is False and "不可用" in resp["error"]


def test_mode_prompts_and_validation():
    # 默认（交易）
    msgs_trade = ai.build_messages("现在追多合适吗？", {"label": "x"}, _cast(), [],
                                   "2026-12-21T10:00:00+08:00", caster="项咏", intent="加仓")
    assert "【模式】交易（trade）" in msgs_trade[1]["content"]
    assert "规则与退出条件" in msgs_trade[0]["content"]
    # 非交易模式：不沿用交易措辞，用本模式 guidance
    msgs_career = ai.build_messages("接受新 offer 是否合宜？", {"label": "x"}, _cast(), [],
                                    "2026-12-21T10:00:00+08:00", caster="项咏", intent="换工作",
                                    mode="事业")
    assert "【模式】事业（career）" in msgs_career[1]["content"]
    sys_career = msgs_career[0]["content"]
    assert "非交易" in sys_career and "不替代专业意见" in sys_career
    assert "事业方向" in sys_career
    assert "规则与退出条件" not in sys_career
    # 校验按 profile：交易模式拒绝交易指令；非交易模式不套用交易专属禁词；通用承诺禁词都拒绝
    data_buy = valid_ai_data(reading="建议买入")
    assert not ai.validate_output(data_buy, [], mode="trade")[0]
    assert ai.validate_output(data_buy, [], mode="career")[0]
    data_promise = valid_ai_data(reading="卦象保证成功")
    assert not ai.validate_output(data_promise, [], mode="career")[0]
    assert not ai.validate_output(data_promise, [], mode="trade")[0]
