"""Telegram Bot API 客户端（同步 requests 长轮询）。

交互层复用自 `~/Developer/life/relationships/relationsbot/telegram_client.py`（2026-12-20），
只保留 YiDuan 需要的文字收发/轮询方法；日志对 bot token 脱敏。
- 不需要公网 IP/域名；发送默认纯文本；超长自动按行分条（Telegram 限 4096）。
- getUpdates 的 offset 由调用方持久化（RecordStore.kv）。
- macOS 下 requests 会自动走系统代理（Telegram 连通依赖本机代理常驻）。
"""
from __future__ import annotations

import logging
import re

import requests

log = logging.getLogger("yiduan.telegram")

CHUNK_LIMIT = 3900

# 异常串/URL 里的 bot token 形态（日志脱敏兜底）
TOKEN_RE = re.compile(r"bot[0-9]{6,}:[A-Za-z0-9_-]+")


def split_message(text: str, limit: int = CHUNK_LIMIT):
    """按行切分长文本，保证每条 ≤ limit 字符（单行超长则硬切）。"""
    text = str(text or "")
    if not text:
        return []
    if len(text) <= limit:
        return [text]
    chunks, buf = [], ""
    for line in text.splitlines(keepends=True):
        while len(line) > limit:
            if buf:
                chunks.append(buf)
                buf = ""
            chunks.append(line[:limit])
            line = line[limit:]
        if len(buf) + len(line) > limit:
            chunks.append(buf)
            buf = line
        else:
            buf += line
    if buf:
        chunks.append(buf)
    return chunks


class TelegramClient:
    def __init__(self, token: str, timeout: int = 70):
        self.token = str(token or "").strip()
        self.api = f"https://api.telegram.org/bot{self.token}"
        self.timeout = timeout

    def redact(self, text) -> str:
        """日志脱敏：异常串/URL 里可能带 bot token，落日志前替换掉。"""
        text = str(text or "")
        if self.token:
            text = text.replace(self.token, "<token>")
        return TOKEN_RE.sub("bot<token>", text)

    def get_me(self) -> dict:
        try:
            resp = requests.get(f"{self.api}/getMe", timeout=10)
        except requests.RequestException as exc:
            return {"ok": False, "error": self.redact(exc)}
        try:
            return resp.json()
        except ValueError:
            return {"ok": False, "error": f"非 JSON 响应: {self.redact(resp.text[:120])}"}

    def get_updates(self, offset: int, timeout: int = 25, limit: int = 20) -> list:
        try:
            resp = requests.post(
                f"{self.api}/getUpdates",
                json={"offset": int(offset), "limit": limit, "timeout": timeout},
                timeout=timeout + 10,
            )
            data = resp.json()
        except requests.RequestException as exc:
            log.warning("getUpdates 异常（将重试）: %s", self.redact(exc))
            return []
        except ValueError:
            log.warning("getUpdates 响应非 JSON")
            return []
        if not data.get("ok"):
            log.warning("getUpdates 失败: %s", self.redact(str(data)[:200]))
            return []
        return data.get("result") or []

    def send_message(self, chat_id, text: str) -> bool:
        chunks = split_message(text)
        ok = True
        for chunk in chunks:
            payload = {"chat_id": chat_id, "text": chunk}
            try:
                resp = requests.post(f"{self.api}/sendMessage", json=payload, timeout=30)
                data = resp.json()
                if not data.get("ok"):
                    log.error("sendMessage 失败: %s", self.redact(str(data)[:200]))
                    ok = False
            except requests.RequestException as exc:
                log.error("sendMessage 异常: %s", self.redact(exc))
                ok = False
            except ValueError:
                log.error("sendMessage 响应非 JSON")
                ok = False
        return ok

    def answer_callback_query(self, callback_query_id, text: str = "") -> bool:
        payload = {"callback_query_id": str(callback_query_id)}
        if text:
            payload["text"] = str(text)[:200]
        try:
            resp = requests.post(f"{self.api}/answerCallbackQuery", json=payload, timeout=15)
            data = resp.json()
            return bool(data.get("ok"))
        except (requests.RequestException, ValueError) as exc:
            log.error("answerCallbackQuery 异常: %s", self.redact(exc))
            return False
