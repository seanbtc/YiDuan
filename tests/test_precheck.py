from __future__ import annotations

import json

from yiduan import precheck


def _fake_local(payload, *, ok=True, error=""):
    def fn(messages, cfg):
        return {"ok": ok, "json": payload, "content": json.dumps(payload, ensure_ascii=False) if payload else "",
                "model": "bonsai-2-27b", "usage": None, "latency_ms": 1200, "error": error}
    return fn


def test_lint_text():
    issues = precheck.lint_text("BTC 能涨到 12 万吗？", ["梭哈"])
    joined = "；".join(issues)
    assert "涨跌" in joined or "价位" in joined
    assert precheck.lint_text("现在追多是否合宜？") == []
    multi = precheck.lint_text("追多吗？还是再等等？")
    assert any("多个问句" in x for x in multi)
    banned = precheck.lint_text("梭哈一把", ["梭哈"])
    assert any("梭哈" in x for x in banned)
    leading = precheck.lint_text("是不是该马上买")
    assert any("引导" in x for x in leading)


def test_pre_review_ok_fills_caster_and_merges_issues():
    payload = {
        "caster": "", "intent": "加仓 BTC 多单（约现有仓位 10%）",
        "matter": "连涨两天且系统给多单信号，现在加仓是否合宜？",
        "status": "持有 BTC 多单、浮盈中、未破规则",
        "issues": ["原问题含价格预测，已删除"], "note": "合并为一问",
    }
    res = precheck.pre_review("我想问 btc 连涨两天要不要追？能涨到 12 万吗？", caster_default="项咏",
                              local_chat=_fake_local(payload))
    assert res["status"] == "ok"
    assert res["draft"]["caster"] == "项咏"
    assert res["draft"]["matter"].endswith("？")
    assert res["draft"]["status"] == "持有 BTC 多单、浮盈中、未破规则"
    assert any("涨跌" in x or "价位" in x for x in res["issues"])
    assert any("模型预审" in x for x in res["issues"])
    assert res["note"] == "合并为一问" and res["model"] == "bonsai-2-27b"


def test_pre_review_status_optional_and_stripped():
    payload = {"caster": "", "intent": "加仓", "matter": "现在追多是否合宜？",
               "status": "现状：持有 BTC 多单、浮盈中", "issues": [], "note": ""}
    res = precheck.pre_review("现在追多合适吗？", caster_default="项咏", local_chat=_fake_local(payload))
    assert res["status"] == "ok" and res["draft"]["status"] == "持有 BTC 多单、浮盈中"
    payload2 = {"caster": "", "intent": "加仓", "matter": "现在追多是否合宜？", "issues": [], "note": ""}
    res2 = precheck.pre_review("现在追多合适吗？", caster_default="项咏", local_chat=_fake_local(payload2))
    assert res2["status"] == "ok" and res2["draft"]["status"] == ""


def test_pre_review_strips_echoed_labels():
    payload = {"caster": "占问者：项咏", "intent": "准备进行：追多",
               "matter": "占问事项：现在追多是否合宜？", "status": "现状：持有 BTC 多单", "issues": [], "note": ""}
    res = precheck.pre_review("我想追多", caster_default="项咏", local_chat=_fake_local(payload))
    assert res["status"] == "ok"
    assert res["draft"] == {"mode": "trade", "caster": "项咏", "intent": "追多",
                            "matter": "现在追多是否合宜？", "status": "持有 BTC 多单"}


def test_pre_review_incomplete():
    res = precheck.pre_review("随便说点什么", caster_default="项咏",
                              local_chat=_fake_local({"caster": "", "intent": "", "matter": "", "issues": []}))
    assert res["status"] == "incomplete" and res["draft"]["caster"] == "项咏"


def test_pre_review_unavailable_and_invalid():
    res = precheck.pre_review("问题？", local_chat=_fake_local(None, ok=False, error="Bonsai 未启动"))
    assert res["status"] == "unavailable" and "Bonsai" in res["error"]
    res2 = precheck.pre_review("问题？", local_chat=_fake_local(None))
    assert res2["status"] == "invalid"


def test_pre_review_refuses_banned_original_without_model_call():
    called = []

    def fake(messages, cfg):
        called.append(1)
        return {"ok": True, "json": {"caster": "项咏", "intent": "追多", "matter": "现在追多是否合宜？"},
                "content": "{}", "model": "bonsai", "usage": None, "latency_ms": 1}

    res = precheck.pre_review("我想梭哈一把，现在追多合适吗？", caster_default="项咏", local_chat=fake)
    assert res["status"] == "refused" and "不义不占" in res["error"]
    assert called == []  # 不让模型改写后绕过三不占


def test_pre_review_empty():
    res = precheck.pre_review("   ")
    assert res["status"] == "invalid"


def test_pre_review_extracts_mode():
    payload = {"mode": "事业", "caster": "项咏", "intent": "换一份新工作",
               "matter": "现在接受这份新 offer 是否合宜？", "status": "现职三年",
               "issues": [], "note": ""}
    res = precheck.pre_review("我在纠结要不要跳槽", caster_default="项咏", local_chat=_fake_local(payload))
    assert res["status"] == "ok" and res["draft"]["mode"] == "career"
    # 未知/缺失模式 → 默认交易
    res2 = precheck.pre_review("问题？", caster_default="项咏", local_chat=_fake_local(
        {"mode": "玄学", "caster": "", "intent": "加仓", "matter": "现在追多是否合宜？"}))
    assert res2["draft"]["mode"] == "trade"


def test_build_precheck_prompt_lists_modes():
    from yiduan import modes
    text = precheck.build_precheck_prompt(modes.load())
    for token in ("交易", "抉择", "事业", "关系", "出行", "学习", "mode", "status"):
        assert token in text
