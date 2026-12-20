from __future__ import annotations

import copy
from collections import Counter

import pytest

from yiduan import casting, hexagram


@pytest.fixture(scope="module")
def rules():
    return casting.load_rules()


def test_fixed_vectors(rules):
    for vec in rules["fixed_vectors"]:
        out = casting.cast(left_counts=vec["left_counts"], rules=rules)
        for key, expected in vec["expect"].items():
            assert out[key] == expected, f"{vec['id']} {key}: {out[key]} != {expected}"


def test_rules_hash_stable(rules):
    assert len(casting.rules_sha256(rules)) == 64
    assert casting.rules_sha256(rules) == casting.rules_sha256(copy.deepcopy(rules))


def test_rules_validation_rejects_tamper(rules):
    bad = copy.deepcopy(rules)
    bad["steps"][0]["divisor"] = 6
    with pytest.raises(ValueError):
        casting.validate_rules(bad)
    bad2 = copy.deepcopy(rules)
    bad2["trigram_map"]["1"] = "坤"
    with pytest.raises(ValueError):
        casting.validate_rules(bad2)


def test_seed_replay_identical(rules):
    a = casting.cast(seed=42, rules=rules)
    b = casting.cast(seed=42, rules=rules)
    for key in ("left_counts", "upper", "lower", "moving_line", "ben_gua", "change_gua",
                "moving_line_title", "change_line_title", "rules_sha256"):
        assert a[key] == b[key]
    c = casting.cast(seed=43, rules=rules)
    assert a["left_counts"] != c["left_counts"] or a["seed"] != c["seed"]


def test_cast_invalid_inputs(rules):
    with pytest.raises(ValueError):
        casting.cast(left_counts=[0, 10, 10], rules=rules)
    with pytest.raises(ValueError):
        casting.cast(left_counts=[1, 2], rules=rules)


def test_distribution_sanity(rules):
    """算法正确性检查：上/下卦 1..8 与变爻 1..6 近似均匀（非预测意义）。"""
    rng = __import__("random").Random(20261220)
    trigram_counts = Counter()
    moving_counts = Counter()
    for _ in range(2400):
        left = [rng.randint(1, 48) for _ in range(3)]
        out = casting.cast(left_counts=left, rules=rules)
        trigram_counts[out["upper"]] += 1
        trigram_counts[out["lower"]] += 1
        moving_counts[out["moving_line"]] += 1
    assert set(trigram_counts) == set(range(1, 9))
    assert all(500 <= v <= 700 for v in trigram_counts.values())  # 期望 600
    assert set(moving_counts) == set(range(1, 7))
    assert all(300 <= v <= 500 for v in moving_counts.values())  # 期望 400


def test_hexagram_table_complete_and_consistent():
    assert len(hexagram.HEXAGRAM_NAMES) == 64
    assert len(set(hexagram.HEXAGRAM_NAMES)) == 64
    for name in hexagram.HEXAGRAM_NAMES:
        info = hexagram.hexagram_info(name)
        assert len(info["lines"]) == 6
        assert hexagram.hexagram_from_lines(info["lines"]) == name
        assert hexagram.trigram_number(info["lines"][:3]) == info["lower"]
        assert hexagram.trigram_number(info["lines"][3:]) == info["upper"]


def test_resolve_name_aliases():
    assert hexagram.resolve_name("乾") == "乾为天"
    assert hexagram.resolve_name("坤") == "坤为地"
    assert hexagram.resolve_name("天地否") == "天地否"
    with pytest.raises(ValueError):
        hexagram.resolve_name("不存在卦")
    with pytest.raises(ValueError):
        hexagram.resolve_name("")


def test_line_titles():
    qian = (1, 1, 1, 1, 1, 1)
    assert [hexagram.line_title(qian, i) for i in range(1, 7)] == [
        "初九", "九二", "九三", "九四", "九五", "上九"]
    kun = (0, 0, 0, 0, 0, 0)
    assert [hexagram.line_title(kun, i) for i in range(1, 7)] == [
        "初六", "六二", "六三", "六四", "六五", "上六"]
    # 蛊 (0,1,1,0,0,1) 六四
    gu = (0, 1, 1, 0, 0, 1)
    assert hexagram.line_title(gu, 4) == "六四"
    with pytest.raises(ValueError):
        hexagram.line_title(gu, 7)


def test_flip_line_and_change_hexagram():
    assert hexagram.flip_line((0, 0, 0, 0, 0, 0), 6) == (0, 0, 0, 0, 0, 1)
    assert hexagram.hexagram_from_lines((0, 0, 0, 0, 0, 1)) == "山地剥"
    with pytest.raises(ValueError):
        hexagram.flip_line((0, 0, 0, 0, 0, 0), 0)
