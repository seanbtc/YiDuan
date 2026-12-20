from __future__ import annotations

from conftest import FakeAIClient, ai_ok_response, valid_ai_data

from yiduan import ai, casting


def _cast():
    return casting.cast(left_counts=[1, 1, 5])  # 乾为天 九五 → 火天大有


def _notes():
    return [{"note_id": "n-abc12345", "text": "九五：飞龙在天，利见大人。高位宜守。",
             "reason": "本卦动爻", "ben_gua": "乾为天", "moving_line": 5, "tags": []}]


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


def test_validate_rejects_trading_instructions():
    for text in ("建议买入", "立即开仓", "仓位 30%", "3倍杠杆", "目标价 100000", "稳赚", "保证收益"):
        data = valid_ai_data(reading=text)
        ok, err, _ = ai.validate_output(data, _notes())
        assert not ok, f"应拒绝: {text}"
    # 非指令性讨论不应误杀
    ok, err, _ = ai.validate_output(valid_ai_data(reading="你问是否应该开仓，卦象提示先守。"), _notes())
    assert ok, err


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
