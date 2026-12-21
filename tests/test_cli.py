from __future__ import annotations

import json

import run as cli


def _patch_settings(monkeypatch, settings):
    monkeypatch.setattr(cli.Settings, "from_env", classmethod(lambda cls, base_dir=None: settings))


def test_cli_cast_list_show_mark_review(monkeypatch, settings, capsys):
    _patch_settings(monkeypatch, settings)
    assert cli.main(["cast", "-q", "现在追多合适吗？", "--intent", "加仓 BTC 多单",
                     "--left-counts", "1,1,5", "--no-ai"]) == 0
    out = capsys.readouterr().out
    assert "【占前告】占问者：项咏；准备进行：加仓 BTC 多单" in out
    assert "占问事项：现在追多合适吗？" in out
    assert "乾为天" in out and "九五" in out and "火天大有" in out
    assert cli.main(["list", "--limit", "5"]) == 0
    listed = capsys.readouterr().out
    assert "r-" in listed and "乾为天" in listed
    rid = listed.split()[0]
    assert cli.main(["show", rid]) == 0
    assert "决策参考" in capsys.readouterr().out
    assert cli.main(["mark", rid, "--helpful", "yes", "--note", "提醒我别追高"]) == 0
    assert "已标记" in capsys.readouterr().out
    assert cli.main(["review", "--since", "14d"]) == 0
    rv = capsys.readouterr().out
    assert "复盘" in rv and "描述统计" in rv


def test_cli_json_and_seed_replay(monkeypatch, settings, capsys):
    _patch_settings(monkeypatch, settings)
    assert cli.main(["cast", "-q", "seed 测试", "--intent", "测试行动",
                     "--seed", "42", "--no-ai", "--json"]) == 0
    r1 = json.loads(capsys.readouterr().out)
    assert r1["caster"] == "项咏" and r1["intent"] == "测试行动"
    assert r1["preamble"].startswith("模式：交易；占问者：项咏；准备进行：测试行动；")
    assert cli.main(["cast", "-q", "seed 测试2", "--intent", "测试行动",
                     "--seed", "42", "--no-ai", "--json"]) == 0
    r2 = json.loads(capsys.readouterr().out)
    for key in ("left_counts", "ben_gua", "change_gua", "moving_line", "moving_line_title"):
        assert r1[key] == r2[key]


def test_cli_requires_intent_and_caster(monkeypatch, settings, capsys):
    import pytest
    _patch_settings(monkeypatch, settings)
    with pytest.raises(SystemExit) as exc:
        cli.main(["cast", "-q", "现在追多合适吗？", "--no-ai"])
    assert exc.value.code == 2
    capsys.readouterr()
    settings.caster_default = ""
    assert cli.main(["cast", "-q", "现在追多合适吗？", "--intent", "加仓", "--no-ai"]) == 3
    assert "占前告" in capsys.readouterr().err


def test_cli_refused_banned(monkeypatch, settings, capsys):
    _patch_settings(monkeypatch, settings)
    assert cli.main(["cast", "-q", "梭哈一把 BTC", "--intent", "梭哈一把", "--no-ai"]) == 3
    err = capsys.readouterr().err
    assert "【不予起卦】" in err and "不义不占" in err


def test_cli_cast_status_note(monkeypatch, settings, capsys):
    _patch_settings(monkeypatch, settings)
    assert cli.main(["cast", "-q", "现在追多合适吗？", "--intent", "加仓 BTC 多单",
                     "--status", "持有 BTC 多单、浮盈中、未破规则",
                     "--left-counts", "1,1,5", "--no-ai", "--json"]) == 0
    rec = json.loads(capsys.readouterr().out)
    assert rec["status_note"] == "持有 BTC 多单、浮盈中、未破规则"
    assert rec["preamble"].endswith("；现状：持有 BTC 多单、浮盈中、未破规则")


def test_cli_notes(monkeypatch, settings, capsys):
    _patch_settings(monkeypatch, settings)
    assert cli.main(["notes", "add", "--gua", "乾为天", "--line", "5",
                     "--text", "九五：飞龙在天，利见大人。", "--tags", "高位,追涨"]) == 0
    note = json.loads(capsys.readouterr().out)
    assert note["note_id"].startswith("n-") and note["moving_line"] == 5
    assert cli.main(["notes", "list"]) == 0
    assert "飞龙在天" in capsys.readouterr().out
    assert cli.main(["notes", "list", "--gua", "坤为地"]) == 0
    assert "为空" in capsys.readouterr().out


def test_cli_errors(monkeypatch, settings, capsys):
    _patch_settings(monkeypatch, settings)
    assert cli.main(["cast", "-q", "现在追多合适吗？", "--intent", "测试行动",
                     "--template", "不存在模板", "--no-ai"]) == 2
    assert "错误" in capsys.readouterr().err
    assert cli.main(["show", "r-missing"]) == 1
    assert cli.main(["mark", "r-missing", "--helpful", "yes"]) == 2


def test_cli_show_ambiguous_prefix(monkeypatch, settings, capsys):
    from yiduan.record import RecordStore
    st = RecordStore(settings.db_path, settings.jsonl_path)
    try:
        st.add({"record_id": "r-dup-1", "created_at": "2026-12-20T10:00:00+08:00",
                "question": "a", "ben_gua": "乾为天", "change_gua": "火天大有",
                "moving_line": 5, "moving_line_title": "九五"})
        st.add({"record_id": "r-dup-2", "created_at": "2026-12-20T10:01:00+08:00",
                "question": "b", "ben_gua": "乾为天", "change_gua": "火天大有",
                "moving_line": 5, "moving_line_title": "九五"})
    finally:
        st.close()
    _patch_settings(monkeypatch, settings)
    assert cli.main(["show", "r-dup"]) == 2
    assert "不唯一" in capsys.readouterr().err


def test_cli_rules(monkeypatch, settings, capsys):
    _patch_settings(monkeypatch, settings)
    assert cli.main(["rules"]) == 0
    out = capsys.readouterr().out
    assert "用占规范" in out and "当前：今日" in out


def test_cli_doctor(monkeypatch, settings, capsys):
    _patch_settings(monkeypatch, settings)
    monkeypatch.setattr(cli.ai, "health", lambda cfg=None, timeout=3.0: {
        "ok": False, "endpoint": "http://127.0.0.1:5010", "error": "refused"})
    # provider=aiservice 且 AIService 不可达 → 自检失败（正式解读依赖它）
    assert cli.main(["doctor"]) == 1
    out = capsys.readouterr().out
    assert "rules: v1" in out and "usage_rules: v1" in out
    assert "caster_default: 项咏" in out and "AIService: 不可达" in out and "notes:" in out
    assert "ai_provider: aiservice" in out and "正式解读依赖 AIService" in out


def test_cli_doctor_ok_with_aiservice(monkeypatch, settings, capsys):
    _patch_settings(monkeypatch, settings)
    monkeypatch.setattr(cli.ai, "health", lambda cfg=None, timeout=3.0: {
        "ok": True, "endpoint": "http://127.0.0.1:5010"})
    assert cli.main(["doctor"]) == 0
    assert "AIService: OK" in capsys.readouterr().out


def test_cli_doctor_local_provider(monkeypatch, settings, capsys):
    settings.ai_provider = "local"
    _patch_settings(monkeypatch, settings)
    monkeypatch.setattr(cli.ai, "local_health", lambda cfg=None, timeout=2.0: {
        "ok": False, "endpoint": "http://127.0.0.1:8080", "error": "refused"})
    assert cli.main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "ai_provider: local" in out and "LocalModel(Bonsai): 未运行" in out


def test_cli_doctor_pre_review_shows_local(monkeypatch, settings, capsys):
    settings.ai_provider = "aiservice"
    settings.pre_review_enabled = True
    _patch_settings(monkeypatch, settings)
    monkeypatch.setattr(cli.ai, "health", lambda cfg=None, timeout=3.0: {
        "ok": True, "endpoint": "http://127.0.0.1:5010"})
    monkeypatch.setattr(cli.ai, "local_health", lambda cfg=None, timeout=2.0: {
        "ok": True, "endpoint": "http://127.0.0.1:8080"})
    assert cli.main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "ai_provider: aiservice" in out and "AIService: OK" in out
    assert "LocalModel(Bonsai): 运行中" in out and "pre_review_enabled: True" in out


def test_cli_precheck(monkeypatch, settings, capsys):
    _patch_settings(monkeypatch, settings)
    monkeypatch.setattr(cli.precheck, "pre_review", lambda text, **kw: {
        "status": "ok", "model": "bonsai-2-27b", "latency_ms": 1234,
        "draft": {"caster": "项咏", "intent": "加仓 BTC 多单", "matter": "现在追多是否合宜？",
                  "status": "持有 BTC 多单、浮盈中"},
        "issues": ["规则预审：含涨跌预测"], "note": "已整理", "error": ""})
    assert cli.main(["precheck", "我想追多"]) == 0
    out = capsys.readouterr().out
    assert "status: ok" in out and "占问者：项咏" in out and "现在追多是否合宜？" in out
    assert "现状：持有 BTC 多单、浮盈中" in out and "未起卦" in out


def test_cli_cast_mode(monkeypatch, settings, capsys):
    _patch_settings(monkeypatch, settings)
    assert cli.main(["cast", "-q", "报这门课是否合宜？", "--intent", "报名进阶课程",
                     "--mode", "学习", "--status", "每周可投入 8 小时",
                     "--left-counts", "1,1,5", "--no-ai", "--json"]) == 0
    rec = json.loads(capsys.readouterr().out)
    assert rec["mode"] == "study"
    assert rec["preamble"].startswith("模式：学习；占问者：项咏；")
