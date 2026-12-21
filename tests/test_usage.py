from __future__ import annotations

import copy
from datetime import datetime

import pytest

from yiduan import usage
from yiduan.notes import BJT

DAY = datetime(2026, 12, 21, 10, 0, tzinfo=BJT)  # 周一 10:00


def _rules():
    return usage.load_rules()


def _add(store, when: datetime, matter="现在追多合适吗？", rid=None):
    rec = {
        "question": matter,
        "created_at": when.isoformat(timespec="seconds"),
        "ben_gua": "乾为天",
        "change_gua": "火天大有",
        "moving_line": 5,
        "moving_line_title": "九五",
        "source": "cli",
    }
    if rid:
        rec["record_id"] = rid
    return store.add(rec)


def test_parse_preamble_multiline_and_semicolon():
    f = usage.parse_preamble("占问者：项咏\n准备进行：加仓 BTC 多单\n占问事项：现在追多合适吗？")
    assert f == {"caster": "项咏", "intent": "加仓 BTC 多单", "matter": "现在追多合适吗？"}
    f2 = usage.parse_preamble("占问者：项咏；准备进行：减仓；占问事项：要不要减半？；模板：持仓")
    assert f2["caster"] == "项咏" and f2["template"] == "持仓"
    assert usage.parse_preamble("今天天气不错") is None
    partial = usage.parse_preamble("占问者：项咏\n准备进行：加仓")
    assert "matter" not in partial
    f3 = usage.parse_preamble("占问者：项咏\n准备进行：加仓\n占问事项：现在追多合适吗？\n现状：持有 BTC 多单、浮盈中、未破规则")
    assert f3["status"] == "持有 BTC 多单、浮盈中、未破规则"


def test_parse_pipe_fields():
    assert usage.parse_pipe_fields("项咏 | 加仓 BTC | 现在追多合适吗？") == ["项咏", "加仓 BTC", "现在追多合适吗？"]
    assert usage.parse_pipe_fields("项咏｜减仓｜要不要减半") == ["项咏", "减仓", "要不要减半"]


def test_format_preamble():
    text = usage.format_preamble(_rules(), "项咏", "加仓 BTC 多单", "现在追多合适吗？")
    assert text == "占问者：项咏；准备进行：加仓 BTC 多单；占问事项：现在追多合适吗？"
    text2 = usage.format_preamble(_rules(), "项咏", "加仓 BTC 多单", "现在追多合适吗？",
                                  status="持有 BTC 多单、浮盈中")
    assert text2.endswith("；现状：持有 BTC 多单、浮盈中")


def test_validate_fields_errors():
    rules = _rules()
    with pytest.raises(usage.CastRefused) as e:
        usage.validate_fields(rules, "", "加仓", "现在追多合适吗？")
    assert e.value.code == "preamble_missing"
    with pytest.raises(usage.CastRefused) as e:
        usage.validate_fields(rules, "项咏", "x", "现在追多合适吗？")
    assert e.value.code == "preamble_short"
    with pytest.raises(usage.CastRefused) as e:
        usage.validate_fields(rules, "项咏", "加仓", "字" * 301)
    assert e.value.code == "preamble_long"
    with pytest.raises(usage.CastRefused) as e:
        usage.validate_fields(rules, "项咏", "梭哈一把", "现在追多合适吗？")
    assert e.value.code == "banned_topic" and "不义不占" in e.value.message
    with pytest.raises(usage.CastRefused) as e:
        usage.validate_fields(rules, "项咏", "加仓", "追多吗？还是再等等？")
    assert e.value.code == "one_matter" and "一事一占" in e.value.message
    with pytest.raises(usage.CastRefused) as e:
        usage.validate_fields(rules, "项咏", "加仓", "现在追多合适吗？", status="字" * 121)
    assert e.value.code == "preamble_long" and "现状" in e.value.message
    with pytest.raises(usage.CastRefused) as e:
        usage.validate_fields(rules, "项咏", "加仓", "现在追多合适吗？", status="已梭哈")
    assert e.value.code == "banned_topic"
    usage.validate_fields(rules, "项咏", "加仓", "现在追多合适吗？", status="持有 BTC 多单、浮盈中")


def test_quiet_hours(strict_store):
    rules = _rules()
    for hour, minute in ((23, 30), (0, 30)):
        now = datetime(2026, 12, 21, hour, minute, tzinfo=BJT)
        with pytest.raises(usage.CastRefused) as e:
            usage.check_allowed(strict_store, rules, "项咏", "加仓", "现在追多合适吗？", now=now)
        assert e.value.code == "quiet_hours" and "子时不占" in e.value.message
    # 01:00 之后允许
    usage.check_allowed(strict_store, rules, "项咏", "加仓", "现在追多合适吗？",
                        now=datetime(2026, 12, 21, 1, 0, tzinfo=BJT))


def test_daily_limit(strict_store):
    rules = _rules()
    _add(strict_store, DAY, "第一件事合适吗？")
    with pytest.raises(usage.CastRefused) as e:
        usage.check_allowed(strict_store, rules, "项咏", "加仓", "第二件事合适吗？",
                            now=DAY.replace(hour=11))
    assert e.value.code == "daily_limit" and "每日上限 1 卦" in e.value.message
    usage.check_allowed(strict_store, rules, "项咏", "加仓", "第二件事合适吗？",
                        now=datetime(2026, 12, 22, 10, 0, tzinfo=BJT))


def test_weekly_limit(strict_store):
    rules = copy.deepcopy(_rules())
    rules["time"].update({"daily_max": 999, "weekly_max": 3})
    for i, day in enumerate((21, 22, 23)):
        _add(strict_store, datetime(2026, 12, day, 10, 0, tzinfo=BJT), f"第{i}件事合适吗？")
    with pytest.raises(usage.CastRefused) as e:
        usage.check_allowed(strict_store, rules, "项咏", "加仓", "第四件事合适吗？",
                            now=datetime(2026, 12, 24, 10, 0, tzinfo=BJT))
    assert e.value.code == "weekly_limit"
    usage.check_allowed(strict_store, rules, "项咏", "加仓", "第四件事合适吗？",
                        now=datetime(2026, 12, 28, 10, 0, tzinfo=BJT))  # 下周一


def test_monthly_limit(strict_store):
    rules = copy.deepcopy(_rules())
    rules["time"].update({"daily_max": 999, "weekly_max": 999, "monthly_max": 2})
    _add(strict_store, datetime(2026, 12, 1, 10, 0, tzinfo=BJT), "第一件事合适吗？")
    _add(strict_store, datetime(2026, 12, 8, 10, 0, tzinfo=BJT), "第二件事合适吗？")
    with pytest.raises(usage.CastRefused) as e:
        usage.check_allowed(strict_store, rules, "项咏", "加仓", "第三件事合适吗？",
                            now=datetime(2026, 12, 15, 10, 0, tzinfo=BJT))
    assert e.value.code == "monthly_limit"
    usage.check_allowed(strict_store, rules, "项咏", "加仓", "第三件事合适吗？",
                        now=datetime(2027, 1, 4, 10, 0, tzinfo=BJT))


def test_same_matter_never_recast(strict_store):
    rules = _rules()
    _add(strict_store, DAY, "现在追多合适吗？", rid="r-old-1")
    # 同一事项（标点不同）→ 永不再占
    with pytest.raises(usage.CastRefused) as e:
        usage.check_allowed(strict_store, rules, "项咏", "加仓", "现在追多合适吗",
                            now=datetime(2026, 12, 25, 10, 0, tzinfo=BJT))
    assert e.value.code == "same_matter"
    assert "初筮告" in e.value.message and "r-old-1" in e.value.message
    # 不同事项（且跨日）→ 允许
    usage.check_allowed(strict_store, rules, "项咏", "加仓", "要不要先减一半？",
                        now=datetime(2026, 12, 22, 10, 0, tzinfo=BJT))


def test_same_matter_disabled_when_null(strict_store):
    rules = copy.deepcopy(_rules())
    rules["time"].update({"same_matter_cooldown_days": None, "daily_max": 999})
    _add(strict_store, DAY, "现在追多合适吗？")
    usage.check_allowed(strict_store, rules, "项咏", "加仓", "现在追多合适吗？",
                        now=DAY.replace(hour=11))


def test_limits_status_and_format(strict_store):
    _add(strict_store, DAY, "第一件事合适吗？")
    rules = _rules()
    st = usage.limits_status(strict_store, rules, now=DAY.replace(hour=12))
    assert st == {"day": 1, "day_max": 1, "week": 1, "week_max": 3, "month": 1, "month_max": 10}
    text = usage.format_rules(rules, st)
    assert "用占规范 v1" in text and "每日 1 卦" in text and "子时不占" in text
    assert "今日 1/1" in text and "初筮告" in text


def test_parse_preamble_with_mode():
    f = usage.parse_preamble("模式：事业\n占问者：项咏\n准备进行：换工作\n占问事项：接受新 offer 是否合宜？")
    assert f["mode"] == "事业" and f["caster"] == "项咏"
    f2 = usage.parse_preamble("占问模式：抉择；占问者：项咏；准备进行：选方案；占问事项：选 A 是否合宜？")
    assert f2["mode"] == "抉择"


def test_format_preamble_with_mode():
    text = usage.format_preamble(_rules(), "项咏", "换工作", "接受新 offer 是否合宜？",
                                 mode_label="事业")
    assert text == "模式：事业；占问者：项咏；准备进行：换工作；占问事项：接受新 offer 是否合宜？"
    text2 = usage.format_preamble(_rules(), "项咏", "换工作", "接受新 offer 是否合宜？",
                                  status="在职三年", mode_label="事业")
    assert text2.startswith("模式：事业；") and text2.endswith("；现状：在职三年")


def test_validate_mode():
    rules = _rules()
    with pytest.raises(usage.CastRefused) as e:
        usage.validate_fields(rules, "项咏", "换工作", "接受新 offer 是否合宜？", mode="玄学")
    assert e.value.code == "unknown_mode" and "可用模式" in e.value.message
    usage.validate_fields(rules, "项咏", "换工作", "接受新 offer 是否合宜？", mode="事业")
    usage.validate_fields(rules, "项咏", "换工作", "接受新 offer 是否合宜？", mode="career")
    usage.validate_fields(rules, "项咏", "换工作", "接受新 offer 是否合宜？", mode="")
