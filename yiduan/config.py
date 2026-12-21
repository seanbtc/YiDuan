"""配置与路径（.env 加载、Telegram/路径/AI 开关/占者默认名）。"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]


def load_env_file(path=None) -> int:
    """加载 KEY=VALUE 形式的 .env 到 os.environ（不覆盖已存在变量）。返回加载条数。"""
    p = Path(path) if path else BASE_DIR / ".env"
    if not p.exists():
        return 0
    count = 0
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
            count += 1
    return count


def _split_users(raw: str) -> set[str]:
    return {x.strip() for x in str(raw or "").replace("，", ",").replace(" ", ",").split(",") if x.strip()}


@dataclass
class Settings:
    base_dir: Path = BASE_DIR
    runtime_dir: Path = field(default=None)
    db_path: Path = field(default=None)
    jsonl_path: Path = field(default=None)
    notes_path: Path = field(default=None)
    rules_path: Path = field(default=None)
    usage_rules_path: Path = field(default=None)
    questions_path: Path = field(default=None)
    ai_config_path: Path = field(default=None)
    bot_token: str = ""
    allowed_users: set[str] = field(default_factory=set)
    caster_default: str = ""
    ai_enabled: bool = True
    ai_provider: str = ""
    pre_review_enabled: bool = True
    env_loaded: int = 0

    def __post_init__(self):
        base = Path(self.base_dir)
        self.base_dir = base
        self.runtime_dir = Path(self.runtime_dir) if self.runtime_dir else base / "runtime"
        self.db_path = Path(self.db_path) if self.db_path else self.runtime_dir / "records.db"
        self.jsonl_path = Path(self.jsonl_path) if self.jsonl_path else self.runtime_dir / "records.jsonl"
        self.notes_path = Path(self.notes_path) if self.notes_path else base / "data" / "notes.jsonl"
        self.rules_path = Path(self.rules_path) if self.rules_path else base / "config" / "casting_rules.v1.json"
        self.usage_rules_path = (
            Path(self.usage_rules_path) if self.usage_rules_path else base / "config" / "usage_rules.v1.json"
        )
        self.questions_path = Path(self.questions_path) if self.questions_path else base / "config" / "questions.json"
        self.ai_config_path = Path(self.ai_config_path) if self.ai_config_path else base / "config" / "ai.json"
        if isinstance(self.allowed_users, (list, tuple)):
            self.allowed_users = set(self.allowed_users)

    @classmethod
    def from_env(cls, base_dir=None) -> "Settings":
        base = Path(base_dir or os.getenv("YIDUAN_BASE_DIR") or BASE_DIR)
        env_loaded = load_env_file(base / ".env")
        ai_enabled = str(os.getenv("YIDUAN_AI_ENABLED", "1")).strip().lower() not in ("0", "false", "no", "off")
        pre_review = str(os.getenv("YIDUAN_PRE_REVIEW", "1")).strip().lower() not in ("0", "false", "no", "off")
        return cls(
            base_dir=base,
            bot_token=str(os.getenv("YIDUAN_BOT_TOKEN") or "").strip(),
            allowed_users=_split_users(os.getenv("YIDUAN_ALLOWED_USERS") or ""),
            caster_default=str(os.getenv("YIDUAN_CASTER") or "").strip(),
            ai_enabled=ai_enabled,
            ai_provider=str(os.getenv("YIDUAN_AI_PROVIDER") or "").strip().lower(),
            pre_review_enabled=pre_review,
            env_loaded=env_loaded,
        )
