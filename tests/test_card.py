from __future__ import annotations

from yiduan import card


def _record(**kw):
    rec = {
        "record_id": "r-20261220-100000-aaaa",
        "created_at": "2026-12-20T10:00:00+08:00",
        "question": "现在追多合适吗？",
        "template": "open_timing",
        "template_label": "开仓时机",
        "caster": "项咏",
        "intent": "加仓 BTC 多单",
        "matter": "现在追多合适吗？",
        "status_note": "持有 BTC 多单、浮盈中、未破规则",
        "preamble": "占问者：项咏；准备进行：加仓 BTC 多单；占问事项：现在追多合适吗？；现状：持有 BTC 多单、浮盈中、未破规则",
        "source": "cli",
        "ben_gua": "乾为天",
        "change_gua": "火天大有",
        "moving_line": 5,
        "moving_line_title": "九五",
        "ben_lines": [1, 1, 1, 1, 1, 1],
        "change_lines": [1, 1, 1, 1, 0, 1],
        "notes_hit": [{"note_id": "n-abc12345", "text": "九五：飞龙在天。", "reason": "本卦动爻"}],
        "ai_status": "ok",
        "ai_model": "fake-model",
        "ai_json": {
            "gua_xiang": "本卦乾为天",
            "reading": "宜先确认退出条件。",
            "tendency": "宜守",
            "key_points": ["要点A"],
            "risks": ["风险A"],
            "reflection_questions": ["问题1", "问题2", "问题3"],
            "discipline_checks": ["检查A"],
            "citations": [{"note_id": "n-abc12345", "quote": "九五：飞龙在天。"}],
        },
        "ai_error": "",
    }
    rec.update(kw)
    return rec


def test_render_card_ok():
    tpl = card.load_questions()["templates"]["open_timing"]
    text = card.render_card(_record(), tpl)
    for token in ("【YiDuan · 决策参考】", "【占前告】占问者：项咏；准备进行：加仓 BTC 多单",
                  "占问事项：现在追多合适吗？", "现状：持有 BTC 多单、浮盈中、未破规则",
                  "本卦：乾为天", "动爻：九五", "之卦：火天大有",
                  "上九 ━━━━━━", "九五 ━━━━━━  ← 动", "n-abc12345", "倾向：宜守",
                  "风险A", "反思问题：", "1. 问题1", "引用（自录断辞）", card.DISCLAIMER,
                  "/标记 r-20261220-100000-aaaa"):
        assert token in text, token


def test_render_card_fallback_disabled():
    tpl = card.load_questions()["templates"]["open_timing"]
    rec = _record(ai_status="disabled", ai_json=None, ai_error="AI 已关闭", tendency=None)
    text = card.render_card(rec, tpl)
    assert "AI 解读未启用" in text
    assert "反思问题（模板）：" in text
    assert "1. " in text
    assert "倾向：" not in text
    assert card.DISCLAIMER in text


def test_render_card_rejected_reason():
    tpl = card.load_questions()["templates"]["free"]
    rec = _record(ai_status="rejected", ai_json=None, ai_error="AI 输出含越界字段", tendency=None)
    text = card.render_card(rec, tpl)
    assert "未通过合规校验" in text and "AI 输出含越界字段" in text


def test_format_record_line():
    line = card.format_record_line(_record(tendency="宜守", repeated_of="r-old", user_mark="yes"))
    assert "r-20261220-100000-aaaa" in line and "重占" in line and "倾向:宜守" in line and "标记:yes" in line


def test_list_templates_and_resolve():
    qcfg = card.load_questions()
    assert "open_timing" in card.list_templates(qcfg)
    key, tpl = card.resolve_template(qcfg, "开仓")
    assert key == "open_timing" and tpl["label"] == "开仓时机"
    key2, _ = card.resolve_template(qcfg, "")
    assert key2 == "free"
    try:
        card.resolve_template(qcfg, "不存在")
    except ValueError:
        pass
    else:
        raise AssertionError("应抛错")


def test_render_card_mode_general():
    tpl = card.load_questions()["templates"]["free"]
    rec = _record(mode="career", template="free", template_label="自由提问",
                  status_note="现职三年，新 offer 本周五前答复")
    text = card.render_card(rec, tpl)
    assert "模式：事业（career）" in text
    assert "不替代专业意见" in text and "不构成投资建议或交易指令" not in text
    # 默认交易模式
    text_trade = card.render_card(_record(), card.load_questions()["templates"]["open_timing"])
    assert "模式：交易（trade）" in text_trade and card.DISCLAIMER in text_trade
