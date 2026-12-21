from __future__ import annotations

from yiduan import main as ymain


class FakeTelegram:
    def __init__(self):
        self.sent = []

    def send_message(self, chat_id, text):
        self.sent.append((chat_id, text))
        return True


def test_extract_message():
    info = ymain.extract_message({"message": {"chat": {"id": 1001}, "from": {"id": 42}, "text": " hi "}})
    assert info == {"chat_id": 1001, "user_id": "42", "text": "hi"}
    assert ymain.extract_message({})["chat_id"] is None


def test_handle_update_allowlist(settings, store):
    from yiduan.flows import Flows
    flows = Flows(store, settings)
    tg = FakeTelegram()
    ymain.handle_update(flows, tg, {"message": {"chat": {"id": 1}, "from": {"id": 999}, "text": "hi"}}, {"42"})
    assert tg.sent == [] and store.list(limit=1) == []
    ymain.handle_update(flows, tg, {"message": {"chat": {"id": 1}, "from": {"id": 42}, "text": "/帮助"}}, {"42"})
    assert len(tg.sent) == 1 and "YiDuan" in tg.sent[0][1]
    ymain.handle_update(flows, tg, {"message": {"chat": {"id": 1}, "from": {"id": 42}}}, {"42"})
    assert "只支持文字" in tg.sent[-1][1]


def test_run_check(settings, monkeypatch, capsys):
    settings.allowed_users = {"42"}
    settings.bot_token = ""
    monkeypatch.setattr(ymain.ai, "health", lambda cfg=None, timeout=3.0: {
        "ok": False, "endpoint": "http://127.0.0.1:5010", "error": "refused"})
    # provider=aiservice 且 AIService 不可达 → 自检失败
    assert ymain.run_check(settings) == 1
    out = capsys.readouterr().out
    assert "起卦规则：v1" in out and "用占规范：v1" in out and "占者默认名：项咏" in out
    assert "白名单：1 个用户" in out and "AIService：不可达" in out
    assert "AI 提供方：aiservice" in out and "正式解读依赖 AIService" in out
    assert "占问模式：6 个" in out
    settings.allowed_users = set()
    assert ymain.run_check(settings) == 1


def test_run_check_local_provider_ok(settings, monkeypatch, capsys):
    settings.allowed_users = {"42"}
    settings.ai_provider = "local"
    monkeypatch.setattr(ymain.ai, "local_health", lambda cfg=None, timeout=2.0: {
        "ok": True, "endpoint": "http://127.0.0.1:8080"})
    assert ymain.run_check(settings) == 0
    out = capsys.readouterr().out
    assert "AI 提供方：local" in out and "LocalModel(Bonsai)：运行中" in out


def test_handle_update_exception_replies(settings, store):
    from yiduan.flows import Flows

    class BoomFlows:
        def handle(self, chat_id, user_id, text):
            raise RuntimeError("boom")

    tg = FakeTelegram()
    ymain.handle_update(BoomFlows(), tg, {"message": {"chat": {"id": 1}, "from": {"id": 42}, "text": "hi"}}, {"42"})
    assert len(tg.sent) == 1 and "处理失败" in tg.sent[0][1]
