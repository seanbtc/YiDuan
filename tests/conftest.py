from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from yiduan.config import Settings  # noqa: E402
from yiduan.record import RecordStore  # noqa: E402


def _write_relaxed_usage_rules(base: Path) -> Path:
    real = json.loads((BASE_DIR / "config" / "usage_rules.v1.json").read_text(encoding="utf-8"))
    r = copy.deepcopy(real)
    r["time"].update({
        "daily_max": 999, "weekly_max": 999, "monthly_max": 999,
        "quiet_hours": [], "same_matter_cooldown_days": None, "confirm_ttl_minutes": 10,
    })
    p = base / "usage_rules.test.json"
    p.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    return p


def _make_settings(base: Path, usage_rules_path: Path, ai_enabled: bool = False) -> Settings:
    return Settings(
        base_dir=base,
        runtime_dir=base / "runtime",
        db_path=base / "runtime" / "records.db",
        jsonl_path=base / "runtime" / "records.jsonl",
        notes_path=base / "data" / "notes.jsonl",
        rules_path=BASE_DIR / "config" / "casting_rules.v1.json",
        usage_rules_path=usage_rules_path,
        questions_path=BASE_DIR / "config" / "questions.json",
        ai_config_path=BASE_DIR / "config" / "ai.json",
        caster_default="项咏",
        ai_enabled=ai_enabled,
        pre_review_enabled=False,
    )


@pytest.fixture
def settings(tmp_path):
    base = tmp_path / "relaxed"
    base.mkdir()
    usage_path = _write_relaxed_usage_rules(base)
    return _make_settings(base, usage_path)


@pytest.fixture
def strict_settings(tmp_path):
    base = tmp_path / "strict"
    base.mkdir()
    return _make_settings(base, BASE_DIR / "config" / "usage_rules.v1.json")


@pytest.fixture
def store(settings):
    st = RecordStore(settings.db_path, settings.jsonl_path)
    yield st
    st.close()


@pytest.fixture
def strict_store(strict_settings):
    st = RecordStore(strict_settings.db_path, strict_settings.jsonl_path)
    yield st
    st.close()


class FakeAIClient:
    def __init__(self, response=None, exc=None):
        self.response = response
        self.exc = exc
        self.calls = []

    def chat(self, messages, **kwargs):
        self.calls.append({"messages": messages, "kwargs": kwargs})
        if self.exc is not None:
            raise self.exc
        return self.response


def valid_ai_data(**overrides):
    data = {
        "gua_xiang": "本卦乾为天，动爻九五，之卦火天大有；象意偏刚健、宜守正。",
        "reading": "无自录断辞，仅按卦象象意作参考性解读：当前更适合先确认自己的计划与退出条件。",
        "tendency": "宜守",
        "key_points": ["先写清楚退出条件", "别被短期波动牵着走"],
        "risks": ["情绪化追高", "把希望当依据"],
        "reflection_questions": ["这是系统信号还是情绪？", "最坏会怎样？", "退出条件是什么？"],
        "discipline_checks": ["先停 10 分钟再决定"],
        "citations": [],
    }
    data.update(overrides)
    return data


def ai_ok_response(data=None, **overrides):
    return {
        "ok": True,
        "json": data if data is not None else valid_ai_data(**overrides),
        "content": "{}",
        "model": "fake-model",
        "usage": {"prompt_tokens": 10, "completion_tokens": 20},
        "latency_ms": 123,
    }
