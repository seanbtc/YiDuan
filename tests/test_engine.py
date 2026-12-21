from __future__ import annotations

import pytest
from conftest import FakeAIClient, ai_ok_response

from yiduan import engine, notes as notes_mod, usage

CASTER = "项咏"
INTENT = "加仓 BTC 多单"


def test_cast_session_no_ai_with_notes(settings, store):
    notes_mod.add_note(settings.notes_path, "乾为天", 5, "九五：飞龙在天，利见大人。高位宜守。")
    notes_mod.add_note(settings.notes_path, "火天大有", "-", "大有：顺天休命。")
    res = engine.cast_session(store, settings, "现在追多合适吗？", template="open_timing",
                              left_counts=[1, 1, 5], source="cli", caster=CASTER, intent=INTENT)
    rec = res["record"]
    assert rec["ben_gua"] == "乾为天" and rec["change_gua"] == "火天大有"
    assert rec["moving_line"] == 5 and rec["moving_line_title"] == "九五"
    assert rec["template"] == "open_timing" and rec["template_label"] == "开仓时机"
    assert rec["caster"] == CASTER and rec["intent"] == INTENT and rec["matter"] == "现在追多合适吗？"
    assert rec["preamble"] == "模式：交易；占问者：项咏；准备进行：加仓 BTC 多单；占问事项：现在追多合适吗？"
    assert rec["usage_rules_version"] == "v1" and rec["usage_rules_sha256"]
    assert rec["ai_status"] == "disabled" and rec["ai_json"] is None
    assert [h["reason"] for h in res["notes_hit"]] == ["本卦动爻", "之卦通断"]
    assert "【占前告】占问者：项咏；准备进行：加仓 BTC 多单" in res["card"]
    assert "占问事项：现在追多合适吗？" in res["card"]
    assert "九五：飞龙在天" in res["card"]
    assert "AI 解读未启用" in res["card"]
    assert store.get(rec["record_id"])["ben_gua"] == "乾为天"


def test_cast_session_status_note(settings, store):
    res = engine.cast_session(store, settings, "现在追多合适吗？", left_counts=[1, 1, 5],
                              caster=CASTER, intent=INTENT,
                              status="持有 BTC 多单、浮盈中、未破规则")
    rec = res["record"]
    assert rec["status_note"] == "持有 BTC 多单、浮盈中、未破规则"
    assert rec["preamble"].endswith("；现状：持有 BTC 多单、浮盈中、未破规则")
    assert "现状：持有 BTC 多单、浮盈中、未破规则" in res["card"]


def test_cast_session_ai_ok(settings, store):
    settings.ai_enabled = True
    cli = FakeAIClient(ai_ok_response())
    res = engine.cast_session(store, settings, "测试 AI", left_counts=[1, 1, 5],
                              ai_client=cli, caster=CASTER, intent=INTENT)
    rec = res["record"]
    assert rec["ai_status"] == "ok" and rec["ai_model"] == "fake-model"
    assert rec["tendency"] == "宜守" and rec["ai_json"]["tendency"] == "宜守"
    assert rec["ai_usage"]["completion_tokens"] == 20
    assert rec["prompt_hash"] and rec["latency_ms"] == 123
    assert "当前更适合先确认自己的计划与退出条件" in res["card"]
    user_msg = cli.calls[0]["messages"][1]["content"]
    assert "【占前告】占问者：项咏；准备进行：加仓 BTC 多单" in user_msg
    assert "【占问事项】测试 AI" in user_msg
    assert "【现状】（未填写）" in user_msg


def test_cast_session_ai_rejected_fallback(settings, store):
    settings.ai_enabled = True
    cli = FakeAIClient(ai_ok_response(reading="建议买入"))
    res = engine.cast_session(store, settings, "测试拒绝", left_counts=[1, 1, 5],
                              ai_client=cli, caster=CASTER, intent=INTENT)
    rec = res["record"]
    assert rec["ai_status"] == "rejected" and rec["ai_json"] is None and rec["tendency"] is None
    assert "未通过合规校验" in res["card"]


def test_cast_session_use_ai_false_overrides(settings, store):
    settings.ai_enabled = True
    cli = FakeAIClient(ai_ok_response())
    res = engine.cast_session(store, settings, "关闭 AI", left_counts=[1, 1, 5],
                              use_ai=False, ai_client=cli, caster=CASTER, intent=INTENT)
    assert res["record"]["ai_status"] == "disabled" and not cli.calls


def test_cast_session_validation(settings, store):
    with pytest.raises(ValueError):
        engine.cast_session(store, settings, "   ", caster=CASTER, intent=INTENT)
    with pytest.raises(ValueError):
        engine.cast_session(store, settings, "x" * 1001, caster=CASTER, intent=INTENT)
    with pytest.raises(usage.CastRefused):
        engine.cast_session(store, settings, "现在追多合适吗？", caster=CASTER, intent="")


def test_cast_session_repeated_flag_store(settings, store):
    r1 = engine.cast_session(store, settings, "同一个问题？", left_counts=[1, 1, 5],
                             caster=CASTER, intent=INTENT)["record"]
    r2 = engine.cast_session(store, settings, "同一个问题", left_counts=[7, 13, 4],
                             caster=CASTER, intent=INTENT)["record"]
    assert r1.get("repeated_of") is None
    assert r2["repeated_of"] == r1["record_id"]


def test_cast_session_strict_banned(strict_settings, strict_store):
    with pytest.raises(usage.CastRefused) as e:
        engine.cast_session(strict_store, strict_settings, "梭哈一把 BTC", caster=CASTER,
                            intent="梭哈一把", left_counts=[1, 1, 5])
    assert e.value.code == "banned_topic"
    assert strict_store.list(limit=5) == []


def test_cast_session_mode(settings, store):
    settings.ai_enabled = True
    cli = FakeAIClient(ai_ok_response())
    res = engine.cast_session(store, settings, "接受新 offer 是否合宜？",
                              left_counts=[1, 1, 5], ai_client=cli,
                              caster=CASTER, intent="换一份新工作", mode="事业")
    rec = res["record"]
    assert rec["mode"] == "career"
    assert rec["preamble"].startswith("模式：事业；占问者：项咏；")
    assert "模式：事业（career）" in res["card"]
    system_prompt = cli.calls[0]["messages"][0]["content"]
    assert "非交易" in system_prompt and "规则与退出条件" not in system_prompt
    assert "【模式】事业（career）" in cli.calls[0]["messages"][1]["content"]
    # 默认模式
    res2 = engine.cast_session(store, settings, "现在追多合适吗？", left_counts=[1, 1, 5],
                               use_ai=False, caster=CASTER, intent=INTENT)
    assert res2["record"]["mode"] == "trade"
    assert res2["record"]["preamble"].startswith("模式：交易；")
    # 未知模式
    import pytest
    with pytest.raises(usage.CastRefused) as exc:
        engine.cast_session(store, settings, "现在追多合适吗？", caster=CASTER, intent=INTENT,
                            mode="玄学")
    assert exc.value.code == "unknown_mode"
