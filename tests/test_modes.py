from __future__ import annotations

import copy

import pytest

from yiduan import modes


def test_load_and_fields():
    cfg = modes.load()
    assert cfg["version"] == "v1" and cfg["default"] == "trade"
    assert set(cfg["modes"]) == {"trade", "choice", "career", "relationship", "travel", "study"}
    trade = modes.info("交易")
    assert trade["key"] == "trade" and trade["profile"] == "trading"
    assert "不构成投资建议" in trade["disclaimer"]
    career = modes.info("事业")
    assert career["key"] == "career" and career["profile"] == "general"
    assert "不替代专业意见" in career["disclaimer"]
    assert career["prompt_guidance"]


def test_resolve_aliases_and_unknown():
    assert modes.resolve("trade") == "trade"
    assert modes.resolve("交易") == "trade"
    assert modes.resolve("工作") == "career"
    assert modes.resolve("感情") == "relationship"
    assert modes.resolve("旅行") == "travel"
    assert modes.resolve("考试") == "study"
    assert modes.resolve("通用") == "choice"
    assert modes.resolve("") == "trade"
    assert modes.default_key() == "trade"
    with pytest.raises(modes.UnknownMode) as exc:
        modes.resolve("玄学")
    assert "可用模式" in str(exc.value)


def test_validate_rejects_conflicts():
    bad = copy.deepcopy(modes.load())
    bad["modes"]["career"]["aliases"].append("交易")
    with pytest.raises(ValueError):
        modes.validate(bad)
    bad2 = copy.deepcopy(modes.load())
    bad2["default"] = "nope"
    with pytest.raises(ValueError):
        modes.validate(bad2)
    bad3 = copy.deepcopy(modes.load())
    bad3["modes"]["career"]["profile"] = "weird"
    with pytest.raises(ValueError):
        modes.validate(bad3)
    bad4 = copy.deepcopy(modes.load())
    bad4["modes"]["career"]["disclaimer"] = ""
    with pytest.raises(ValueError):
        modes.validate(bad4)


def test_list_text_and_lines():
    txt = modes.list_text()
    for label in ("交易", "抉择", "事业", "关系", "出行", "学习", "默认 交易"):
        assert label in txt
    lines = modes.list_lines()
    assert len(lines) == 6 and any("事业" in line for line in lines)


def test_split_mode_prefix():
    cfg = modes.load()
    f, ok = modes.split_mode_prefix(["项咏", "加仓", "现在追多合适吗？"], cfg)
    assert ok and f["mode"] == "" and f["status"] == "" and f["caster"] == "项咏"

    f, ok = modes.split_mode_prefix(["项咏", "加仓", "现在追多合适吗？", "浮盈中"], cfg)
    assert ok and f["mode"] == "" and f["status"] == "浮盈中"

    f, ok = modes.split_mode_prefix(["事业", "项咏", "换工作", "现在接受新 offer 是否合宜？"], cfg)
    assert ok and f["mode"] == "事业" and f["caster"] == "项咏" and f["intent"] == "换工作"
    assert f["status"] == ""

    f, ok = modes.split_mode_prefix(["抉择", "项咏", "选方案", "选 A 是否合宜？", "两边各有取舍"], cfg)
    assert ok and f["mode"] == "抉择" and f["status"] == "两边各有取舍"

    f, ok = modes.split_mode_prefix(["模式：学习", "项咏", "报课", "报这门课是否合宜？"], cfg)
    assert ok and f["mode"] == "学习" and modes.resolve(f["mode"]) == "study"

    _, ok = modes.split_mode_prefix(["只有两段", "不行"], cfg)
    assert not ok
    _, ok = modes.split_mode_prefix([], cfg)
    assert not ok
