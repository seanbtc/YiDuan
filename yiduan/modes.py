"""占问模式（v1）：交易 / 抉择 / 事业 / 关系 / 出行 / 学习。

单一配置来源：`config/modes.v1.json`（可用 `YIDUAN_MODES_PATH` 覆盖）。
模式决定：占前告展示、预审提示、AI 提示词 profile + guidance、输出校验范围、卡片免责声明。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_MODES_PATH = BASE_DIR / "config" / "modes.v1.json"

PROFILES = ("trading", "general")


class UnknownMode(ValueError):
    """未知模式（继承 ValueError）。"""


def default_path() -> Path:
    env = os.getenv("YIDUAN_MODES_PATH")
    return Path(env).expanduser() if env else DEFAULT_MODES_PATH


def load(path=None) -> dict:
    p = Path(path) if path else default_path()
    cfg = json.loads(p.read_text(encoding="utf-8"))
    validate(cfg)
    return cfg


def validate(cfg: dict) -> None:
    if not isinstance(cfg, dict) or cfg.get("version") != "v1":
        raise ValueError("模式配置版本需为 v1")
    modes = cfg.get("modes")
    if not isinstance(modes, dict) or not modes:
        raise ValueError("模式配置缺少 modes")
    default = cfg.get("default")
    if default not in modes:
        raise ValueError(f"模式默认值非法: {default!r}")
    seen_labels: set[str] = set()
    for key, info in modes.items():
        if not isinstance(info, dict):
            raise ValueError(f"模式 {key} 配置非法")
        label = str(info.get("label") or "").strip()
        if not label:
            raise ValueError(f"模式 {key} 缺少 label")
        if label in seen_labels:
            raise ValueError(f"模式 label 重复: {label}")
        seen_labels.add(label)
        if info.get("profile") not in PROFILES:
            raise ValueError(f"模式 {key} 的 profile 非法: {info.get('profile')!r}")
        for field in ("desc", "disclaimer", "prompt_guidance"):
            if not str(info.get(field) or "").strip():
                raise ValueError(f"模式 {key} 缺少 {field}")
        if not isinstance(info.get("aliases") or [], list):
            raise ValueError(f"模式 {key} 的 aliases 需为列表")

    # 别名唯一性（key/label/aliases 不能跨模式冲突）
    seen: dict[str, str] = {}
    for key, info in modes.items():
        tokens = {key, info["label"], *[str(a).strip() for a in (info.get("aliases") or []) if str(a).strip()]}
        for token in tokens:
            low = token.lower()
            if low in seen and seen[low] != key:
                raise ValueError(f"模式别名冲突: {token!r}（{seen[low]} / {key}）")
            seen[low] = key


def default_key(cfg: dict | None = None) -> str:
    cfg = cfg or load()
    return str(cfg["default"])


def _alias_map(cfg: dict) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for key, info in cfg["modes"].items():
        tokens = [key, info["label"], *(info.get("aliases") or [])]
        for token in tokens:
            tok = str(token).strip().lower()
            if tok:
                mapping[tok] = key
    return mapping


def resolve(token: str, cfg: dict | None = None) -> str:
    """把 key/label/alias 解析为模式 key；空串返回默认；未知抛 UnknownMode。"""
    cfg = cfg or load()
    raw = str(token or "").strip()
    if not raw:
        return default_key(cfg)
    key = _alias_map(cfg).get(raw.lower())
    if key is None:
        labels = " / ".join(info["label"] for info in cfg["modes"].values())
        raise UnknownMode(f"未知模式「{raw}」；可用模式：{labels}（可省略，默认 {cfg['modes'][cfg['default']]['label']}）")
    return key


def info(mode, cfg: dict | None = None) -> dict:
    """返回模式信息 dict（含 key）；空默认；未知抛 UnknownMode。"""
    cfg = cfg or load()
    key = resolve(mode, cfg)
    data = dict(cfg["modes"][key])
    data["key"] = key
    data.setdefault("aliases", [])
    data.setdefault("examples", {})
    return data


def label(mode, cfg: dict | None = None) -> str:
    return str(info(mode, cfg)["label"])


def list_text(cfg: dict | None = None) -> str:
    cfg = cfg or load()
    default_label = cfg["modes"][cfg["default"]]["label"]
    labels = " / ".join(info["label"] for info in cfg["modes"].values())
    return f"{labels}（可省略，默认 {default_label}）"


def list_lines(cfg: dict | None = None) -> list[str]:
    cfg = cfg or load()
    return [
        f"{info['label']}（{key}）：{info['desc']}"
        + (f" —— 例：{info['examples'].get('matter')}" if info.get("examples", {}).get("matter") else "")
        for key, info in cfg["modes"].items()
    ]


def split_mode_prefix(bits: list[str], cfg: dict | None = None):
    """管道分隔命令的 3–5 段解析。

    - 3 段：[caster, intent, matter]
    - 4 段：首段若可解析为模式 → [mode, caster, intent, matter]；否则 [caster, intent, matter, status]
    - 5 段：[mode, caster, intent, matter, status]
    返回 (fields_dict, ok)。ok=False 时 fields_dict 为空（让调用方回用法提示）。
    """
    cfg = cfg or load()
    parts = [str(x).strip() for x in (bits or [])]
    if not parts:
        return {}, False
    mode_tag = None
    if parts[0].startswith(("模式：", "模式:")):
        mode_tag = parts[0].split("：", 1)[-1].split(":", 1)[-1].strip()
    if len(parts) == 5:
        mode_raw, caster, intent, matter, status = parts
        if mode_raw.startswith(("模式：", "模式:")):
            mode_raw = mode_tag or ""
    elif len(parts) == 4:
        first = mode_tag if mode_tag is not None else parts[0]
        is_mode = mode_tag is not None
        if not is_mode:
            try:
                resolve(first, cfg)
                is_mode = True
            except UnknownMode:
                is_mode = False
        if is_mode:
            mode_raw, caster, intent, matter = parts
            if mode_tag is not None:
                mode_raw = mode_tag
            status = ""
        else:
            mode_raw, (caster, intent, matter, status) = "", (parts[0], parts[1], parts[2], parts[3])
    elif len(parts) == 3:
        mode_raw = ""
        caster, intent, matter = parts
        status = ""
    else:
        return {}, False
    return {"mode": mode_raw, "caster": caster, "intent": intent, "matter": matter, "status": status}, True
