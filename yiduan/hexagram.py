"""八卦 / 六十四卦 基础表与换算（确定性，无 IO）。

卦象约定：
- 八卦编号（略筮法）：1乾 2兑 3离 4震 5巽 6坎 7艮 8坤
- 每卦六爻用 tuple[int] 表示，索引 0=初爻 ... 5=上爻；1=阳爻，0=阴爻
- 每个经卦三爻同样是 下→上（索引 0=初，2=上）
"""
from __future__ import annotations

TRIGRAMS: dict[int, dict] = {
    1: {"name": "乾", "symbol": "☰", "nature": "天", "lines": (1, 1, 1)},
    2: {"name": "兑", "symbol": "☱", "nature": "泽", "lines": (1, 1, 0)},
    3: {"name": "离", "symbol": "☲", "nature": "火", "lines": (1, 0, 1)},
    4: {"name": "震", "symbol": "☳", "nature": "雷", "lines": (1, 0, 0)},
    5: {"name": "巽", "symbol": "☴", "nature": "风", "lines": (0, 1, 1)},
    6: {"name": "坎", "symbol": "☵", "nature": "水", "lines": (0, 1, 0)},
    7: {"name": "艮", "symbol": "☶", "nature": "山", "lines": (0, 0, 1)},
    8: {"name": "坤", "symbol": "☷", "nature": "地", "lines": (0, 0, 0)},
}

TRIGRAM_BY_LINES: dict[tuple[int, int, int], int] = {
    info["lines"]: number for number, info in TRIGRAMS.items()
}

# (上卦编号, 下卦编号) -> 卦名
HEXAGRAM_TABLE: dict[tuple[int, int], str] = {
    # 上乾
    (1, 1): "乾为天", (1, 2): "天泽履", (1, 3): "天火同人", (1, 4): "天雷无妄",
    (1, 5): "天风姤", (1, 6): "天水讼", (1, 7): "天山遁", (1, 8): "天地否",
    # 上兑
    (2, 1): "泽天夬", (2, 2): "兑为泽", (2, 3): "泽火革", (2, 4): "泽雷随",
    (2, 5): "泽风大过", (2, 6): "泽水困", (2, 7): "泽山咸", (2, 8): "泽地萃",
    # 上离
    (3, 1): "火天大有", (3, 2): "火泽睽", (3, 3): "离为火", (3, 4): "火雷噬嗑",
    (3, 5): "火风鼎", (3, 6): "火水未济", (3, 7): "火山旅", (3, 8): "火地晋",
    # 上震
    (4, 1): "雷天大壮", (4, 2): "雷泽归妹", (4, 3): "雷火丰", (4, 4): "震为雷",
    (4, 5): "雷风恒", (4, 6): "雷水解", (4, 7): "雷山小过", (4, 8): "雷地豫",
    # 上巽
    (5, 1): "风天小畜", (5, 2): "风泽中孚", (5, 3): "风火家人", (5, 4): "风雷益",
    (5, 5): "巽为风", (5, 6): "风水涣", (5, 7): "风山渐", (5, 8): "风地观",
    # 上坎
    (6, 1): "水天需", (6, 2): "水泽节", (6, 3): "水火既济", (6, 4): "水雷屯",
    (6, 5): "水风井", (6, 6): "坎为水", (6, 7): "水山蹇", (6, 8): "水地比",
    # 上艮
    (7, 1): "山天大畜", (7, 2): "山泽损", (7, 3): "山火贲", (7, 4): "山雷颐",
    (7, 5): "山风蛊", (7, 6): "山水蒙", (7, 7): "艮为山", (7, 8): "山地剥",
    # 上坤
    (8, 1): "地天泰", (8, 2): "地泽临", (8, 3): "地火明夷", (8, 4): "地雷复",
    (8, 5): "地风升", (8, 6): "地水师", (8, 7): "地山谦", (8, 8): "坤为地",
}

HEXAGRAM_NAMES: tuple[str, ...] = tuple(HEXAGRAM_TABLE.values())
_NAME_TO_KEY: dict[str, tuple[int, int]] = {name: key for key, name in HEXAGRAM_TABLE.items()}

# 纯卦简称（乾 → 乾为天 …）
PURE_ALIASES: dict[str, str] = {
    TRIGRAMS[n]["name"]: HEXAGRAM_TABLE[(n, n)] for n in TRIGRAMS
}


def trigram_number(lines3) -> int:
    key = tuple(int(bool(x)) for x in lines3)
    if key not in TRIGRAM_BY_LINES:
        raise ValueError(f"无效的三爻组合: {lines3!r}")
    return TRIGRAM_BY_LINES[key]


def hexagram_name(upper: int, lower: int) -> str:
    key = (int(upper), int(lower))
    if key not in HEXAGRAM_TABLE:
        raise ValueError(f"无效的上下卦编号: {upper!r}, {lower!r}")
    return HEXAGRAM_TABLE[key]


def resolve_name(text: str) -> str:
    """把用户输入解析为标准 64 卦名（支持纯卦简称：乾/兑/…）。"""
    raw = str(text or "").strip()
    if not raw:
        raise ValueError("卦名不能为空")
    if raw in _NAME_TO_KEY:
        return raw
    if raw in PURE_ALIASES:
        return PURE_ALIASES[raw]
    raise ValueError(f"未知卦名: {raw!r}（可用 /模板 或 64 卦标准名，如 乾为天、坤为地、天地否）")


def hexagram_info(name: str) -> dict:
    """返回 {name, upper, lower, lines, upper_info, lower_info}。"""
    canonical = resolve_name(name)
    upper, lower = _NAME_TO_KEY[canonical]
    u = TRIGRAMS[upper]
    l = TRIGRAMS[lower]
    lines = tuple(l["lines"]) + tuple(u["lines"])
    return {
        "name": canonical,
        "upper": upper,
        "lower": lower,
        "lines": lines,
        "upper_info": u,
        "lower_info": l,
    }


def hexagram_from_lines(lines6) -> str:
    key = tuple(int(bool(x)) for x in lines6)
    if len(key) != 6:
        raise ValueError("需要 6 爻")
    lower = trigram_number(key[:3])
    upper = trigram_number(key[3:])
    return hexagram_name(upper, lower)


def flip_line(lines6, position: int) -> tuple[int, ...]:
    """把 1-based 爻位翻转（阴↔阳），返回新六爻。"""
    if not 1 <= int(position) <= 6:
        raise ValueError(f"爻位需为 1..6: {position!r}")
    out = list(int(bool(x)) for x in lines6)
    idx = int(position) - 1
    out[idx] = 0 if out[idx] else 1
    return tuple(out)


def line_title(lines6, position: int) -> str:
    """爻题：初九/初六、九二/六二 … 上九/上六。"""
    if not 1 <= int(position) <= 6:
        raise ValueError(f"爻位需为 1..6: {position!r}")
    yang = bool(lines6[int(position) - 1])
    num = "九" if yang else "六"
    if position == 1:
        return "初" + num
    if position == 6:
        return "上" + num
    return num + ("二", "三", "四", "五")[position - 2]


def normalize_question(text: str) -> str:
    """归一化问题文本（用于重复占问识别）。"""
    raw = str(text or "").strip().lower()
    drop = " \t\r\n，。！？!?,.、；;：:\"'“”‘’（）()【】[]"
    return "".join(ch for ch in raw if ch not in drop)
