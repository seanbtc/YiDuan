"""高岛流略筮法（三变筮法）起卦引擎。

规则冻结在 ``config/casting_rules.v1.json``（sha256 校验）。
每变：49 签随机分左右两束（左 1..48，右 = 49 - 左），只数左束：
    余数 = 左束本数 % divisor（余 0 取 divisor）
    第一变 → 上卦（÷8）；第二变 → 下卦（÷8）；第三变 → 变爻（÷6，1=初爻..6=上爻）

本模块只做算法；不涉及 AI / 记录 / 网络。
"""
from __future__ import annotations

import hashlib
import json
import random
import secrets
from pathlib import Path

from . import hexagram

BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_RULES_PATH = BASE_DIR / "config" / "casting_rules.v1.json"


def load_rules(path=None) -> dict:
    p = Path(path) if path else DEFAULT_RULES_PATH
    data = json.loads(p.read_text(encoding="utf-8"))
    validate_rules(data)
    return data


def rules_sha256(rules: dict) -> str:
    blob = json.dumps(rules, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def validate_rules(rules: dict) -> None:
    if not isinstance(rules, dict):
        raise ValueError("规则必须为对象")
    if rules.get("version") != "v1":
        raise ValueError(f"不支持的规则版本: {rules.get('version')!r}")
    if rules.get("sticks_used") != 49 or rules.get("taiji_removed") != 1:
        raise ValueError("规则需为 50 签去 1 太极、用 49 签")
    steps = rules.get("steps")
    if not isinstance(steps, list) or len(steps) != 3:
        raise ValueError("规则需含 3 步（上卦/下卦/变爻）")
    expect = [("upper", 8), ("lower", 8), ("moving_line", 6)]
    for step, (target, divisor) in zip(steps, expect):
        if step.get("target") != target or step.get("divisor") != divisor:
            raise ValueError(f"步骤不符: {step!r}")
        if step.get("zero_as") != divisor:
            raise ValueError("余 0 必须取 divisor")
    trigram_map = rules.get("trigram_map") or {}
    if {str(k): v for k, v in trigram_map.items()} != {
        str(n): info["name"] for n, info in hexagram.TRIGRAMS.items()
    }:
        raise ValueError("trigram_map 与内置八卦表不一致")
    vectors = rules.get("fixed_vectors")
    if not isinstance(vectors, list) or len(vectors) < 3:
        raise ValueError("缺少固定向量")
    for v in vectors:
        counts = v.get("left_counts")
        if not isinstance(counts, list) or len(counts) != 3:
            raise ValueError(f"固定向量格式错误: {v!r}")
        if not all(isinstance(c, int) and 1 <= c <= 48 for c in counts):
            raise ValueError(f"固定向量 left_counts 需为 1..48: {v!r}")


def _apply_remainder(left_count: int, divisor: int) -> int:
    return left_count % divisor or divisor


def cast(seed=None, left_counts=None, rules: dict | None = None, rng=None) -> dict:
    """起一卦。

    seed: int/str；提供时用 ``random.Random(seed)`` 复现随机分束。
    left_counts: 直接指定三变左束本数（用于固定向量/测试），此时忽略 seed/rng。
    """
    rules = rules or load_rules()
    validate_rules(rules)

    if left_counts is not None:
        counts = [int(x) for x in left_counts]
        if len(counts) != 3 or not all(1 <= c <= 48 for c in counts):
            raise ValueError("left_counts 需为 3 个 1..48 的整数")
        seed_value = seed
    else:
        if seed is None:
            seed_value = secrets.randbelow(2**63)
        else:
            seed_value = int(seed)
        r = rng if rng is not None else random.Random(seed_value)
        counts = [r.randint(1, 48) for _ in range(3)]

    upper = _apply_remainder(counts[0], 8)
    lower = _apply_remainder(counts[1], 8)
    moving_line = _apply_remainder(counts[2], 6)

    ben_name = hexagram.hexagram_name(upper, lower)
    ben = hexagram.hexagram_info(ben_name)
    ben_lines = ben["lines"]
    change_lines = hexagram.flip_line(ben_lines, moving_line)
    change_name = hexagram.hexagram_from_lines(change_lines)
    change = hexagram.hexagram_info(change_name)

    return {
        "method": rules.get("name") or "高岛流略筮法",
        "rules_version": rules["version"],
        "rules_sha256": rules_sha256(rules),
        "seed": None if seed_value is None else str(seed_value),
        "left_counts": counts,
        "upper": upper,
        "lower": lower,
        "moving_line": moving_line,
        "moving_line_label": f"第{moving_line}爻",
        "ben_gua": ben_name,
        "ben_lines": list(ben_lines),
        "change_gua": change_name,
        "change_lines": list(change_lines),
        "moving_line_title": hexagram.line_title(ben_lines, moving_line),
        "change_line_title": hexagram.line_title(change_lines, moving_line),
    }


def cast_with_seed(seed, rules: dict | None = None) -> dict:
    return cast(seed=seed, rules=rules)
