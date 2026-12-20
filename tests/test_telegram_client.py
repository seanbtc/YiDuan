from __future__ import annotations

from unittest.mock import patch

import requests

from yiduan.telegram_client import TelegramClient, split_message


def test_split_message():
    assert split_message("") == []
    assert split_message("hello") == ["hello"]
    long_text = "\n".join("line-" + str(i) for i in range(1000))
    chunks = split_message(long_text, limit=100)
    assert all(len(c) <= 100 for c in chunks)
    assert "".join(chunks) == long_text
    hard = "x" * 250
    chunks2 = split_message(hard, limit=100)
    assert chunks2 == ["x" * 100, "x" * 100, "x" * 50]


def test_redact_token():
    token = "123456789:ABCdefGHI_jkl"
    cli = TelegramClient(token)
    assert token not in cli.redact(f"https://api.telegram.org/bot{token}/getUpdates")
    assert "bot<token>" in cli.redact(f"url /bot{token}/x")
    assert "bot<token>" in cli.redact("bot987654321:zzz")


def test_get_me_error_redacted():
    token = "123456789:ABCdefGHI_jkl"
    cli = TelegramClient(token)
    with patch("yiduan.telegram_client.requests.get", side_effect=requests.ConnectionError(
            f"https://api.telegram.org/bot{token}/getMe timeout")):
        me = cli.get_me()
    assert me["ok"] is False and token not in me["error"]


def test_send_message_chunks_and_failure():
    cli = TelegramClient("123456789:ABC")
    calls = []

    class Resp:
        status_code = 200

        def json(self):
            return {"ok": True}

    def fake_post(url, json=None, timeout=None):
        calls.append((url, json))
        return Resp()

    with patch("yiduan.telegram_client.requests.post", side_effect=fake_post):
        assert cli.send_message(1, "a" * 5000) is True
    assert len(calls) == 2 and all(c[1]["chat_id"] == 1 for c in calls)
    with patch("yiduan.telegram_client.requests.post", side_effect=requests.ConnectionError("down")):
        assert cli.send_message(1, "hi") is False
