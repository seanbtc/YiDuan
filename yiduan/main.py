"""入口：Telegram（纸飞机）轮询服务；--check 自检。

用法:
    python3 -m yiduan.main            # 常驻运行（手动；无常驻自启）
    python3 -m yiduan.main --check    # 自检后退出
"""
from __future__ import annotations

import argparse
import logging
import queue
import signal
import sys
import threading
import time

from . import __version__, ai, card, casting, modes, notes as notes_mod, usage
from .config import Settings
from .flows import Flows
from .record import RecordStore
from .telegram_client import TelegramClient

log = logging.getLogger("yiduan")


def setup_logging(runtime_dir, verbose=False) -> None:
    runtime_dir.mkdir(parents=True, exist_ok=True)
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:  # noqa: BLE001
        pass
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(runtime_dir / "bot.log", encoding="utf-8"),
        ],
    )


def extract_message(update: dict) -> dict:
    message = update.get("message") or update.get("edited_message") or {}
    chat = message.get("chat") or {}
    user = message.get("from") or {}
    return {
        "chat_id": chat.get("id"),
        "user_id": str(user.get("id") or ""),
        "text": str(message.get("text") or "").strip(),
    }


def send_replies(telegram: TelegramClient, chat_id, replies) -> None:
    for reply in replies or []:
        telegram.send_message(chat_id, str(reply))


def handle_update(flows: Flows, telegram: TelegramClient, update: dict, allowed: set) -> None:
    info = extract_message(update)
    if info["chat_id"] is None:
        return
    if allowed and info["user_id"] not in allowed:
        log.warning("忽略未授权用户 %s", info["user_id"])
        return
    if not info["text"]:
        telegram.send_message(info["chat_id"], "目前只支持文字消息：直接发问题，或 /帮助 查看用法。")
        return
    log.info("消息 [%s]: %s", info["user_id"], info["text"][:80])
    try:
        replies = flows.handle(info["chat_id"], info["user_id"], info["text"])
    except Exception:  # noqa: BLE001
        log.exception("处理消息失败")
        telegram.send_message(info["chat_id"], "处理失败，请稍后重试，或发 /帮助 查看用法。")
        return
    send_replies(telegram, info["chat_id"], replies)


def run_check(settings: Settings) -> int:
    print(f"YiDuan v{__version__} · 自检")
    print(f"[check] .env 加载：{settings.env_loaded} 项（{settings.base_dir / '.env'}）")
    ok = True
    print(f"[check] YIDUAN_BOT_TOKEN：{'已配置' if settings.bot_token else '未配置'}")
    if not settings.bot_token:
        print("[check] 提示：在 YiDuan/.env 配置 YIDUAN_BOT_TOKEN（可从已废弃的 relationships .env 复用）")
    if settings.allowed_users:
        print(f"[check] 白名单：{len(settings.allowed_users)} 个用户 {sorted(settings.allowed_users)}")
    else:
        print("[check] 白名单：未配置（将拒绝启动）")
        ok = False
    try:
        rules = casting.load_rules(settings.rules_path)
        print(f"[check] 起卦规则：{rules['version']} · sha256 {casting.rules_sha256(rules)[:16]}…")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] 起卦规则：失败 {exc}")
        ok = False
    try:
        qcfg = card.load_questions(settings.questions_path)
        print(f"[check] 问题模板：{len(qcfg['templates'])} 个（默认 {qcfg.get('default')}）")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] 问题模板：失败 {exc}")
        ok = False
    try:
        urules = usage.load_rules(settings.usage_rules_path)
        t = urules.get("time") or {}
        print(f"[check] 用占规范：{urules['version']} · 每日 {t.get('daily_max')} / 每周 {t.get('weekly_max')} / "
              f"每月 {t.get('monthly_max')} · 子时 {t.get('quiet_hours')}")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] 用占规范：失败 {exc}")
        ok = False
    try:
        mcfg = modes.load()
        print(f"[check] 占问模式：{len(mcfg['modes'])} 个 · {modes.list_text(mcfg)}")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] 占问模式：失败 {exc}")
        ok = False
    print(f"[check] 占者默认名：{settings.caster_default or '未配置（起卦时须填写占问者）'}")
    try:
        notes = notes_mod.load_notes(settings.notes_path)
        print(f"[check] 自录断辞：{len(notes)} 条（{settings.notes_path}）")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] 自录断辞：失败 {exc}")
        ok = False
    try:
        store = RecordStore(settings.db_path, settings.jsonl_path)
        store.close()
        print(f"[check] 数据库：可写 {settings.db_path}")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] 数据库：失败 {exc}")
        ok = False
    try:
        ai_cfg = ai.load_ai_config(settings.ai_config_path)
        provider = settings.ai_provider or ai.resolve_provider(ai_cfg)
        print(f"[check] AI 提供方：{provider}（YIDUAN_AI_PROVIDER）")
        if provider in ("aiservice", "auto"):
            h = ai.health(ai_cfg)
            if h.get("ok"):
                print(f"[check] AIService：OK {h.get('endpoint')}")
            else:
                print(f"[check] AIService：不可达 {h.get('endpoint')}（{str(h.get('error'))[:120]}）")
                print("[check]   启动：python3 AIService/aiserver.py --config ~/.config/bot/aiservice.json")
                if provider == "aiservice":
                    print("[check]   正式解读依赖 AIService（未启动时仅回退模板卡）")
                    ok = False
        if provider in ("local", "auto") or settings.pre_review_enabled:
            lh = ai.local_health(ai_cfg)
            if lh.get("ok"):
                print(f"[check] LocalModel(Bonsai)：运行中 {lh.get('endpoint')}")
            else:
                print(f"[check] LocalModel(Bonsai)：未运行 {lh.get('endpoint')}（首次调用自动启动，约 20s）")
        print(f"[check] 本地预审：{'开' if settings.pre_review_enabled else '关'}（本地模型整理占前告草稿）")
    except Exception as exc:  # noqa: BLE001
        print(f"[check] AI：检查失败 {exc}")
    if settings.bot_token:
        me = TelegramClient(settings.bot_token).get_me()
        if me.get("ok"):
            print(f"[check] Telegram：OK @{(me.get('result') or {}).get('username', '-')}")
        else:
            print(f"[check] Telegram：失败 {str(me.get('error') or me)[:160]}")
            print("[check]   提示：Telegram 连通依赖本机代理常驻；代理恢复后再跑 --check")
            ok = False
    else:
        print("[check] Telegram：跳过（无 token）")
    return 0 if ok else 1


def run(settings: Settings) -> int:
    store = RecordStore(settings.db_path, settings.jsonl_path)
    telegram = TelegramClient(settings.bot_token)
    flows = Flows(store, settings, telegram=telegram)

    inbox: queue.Queue = queue.Queue()
    stop = threading.Event()

    def poller() -> None:
        offset = int(store.kv_get("telegram_offset", 0) or 0)
        failures = 0
        while not stop.is_set():
            started = time.monotonic()
            updates = telegram.get_updates(offset)
            elapsed = time.monotonic() - started
            if updates or elapsed >= 5:
                if failures >= 3:
                    log.info("getUpdates 已恢复（此前连续失败 %d 次）", failures)
                failures = 0
            else:
                failures += 1
                if failures in (1, 10):
                    log.warning("getUpdates 快速失败（第 %d 次），退避重试", failures)
            for update in updates:
                offset = max(offset, int(update.get("update_id") or 0) + 1)
                store.kv_set("telegram_offset", offset)
                inbox.put(update)
            if not updates and elapsed < 5:
                time.sleep(min(30.0, 3.0 * max(1, failures)))
        log.info("轮询线程退出")

    def worker() -> None:
        while not stop.is_set():
            try:
                update = inbox.get(timeout=1)
            except queue.Empty:
                continue
            try:
                handle_update(flows, telegram, update, settings.allowed_users)
            except Exception:  # noqa: BLE001
                log.exception("处理消息失败")
        log.info("工作线程退出")

    threading.Thread(target=poller, daemon=True, name="yiduan-poller").start()
    threading.Thread(target=worker, daemon=True, name="yiduan-worker").start()

    def _stop(signum=None, frame=None):
        stop.set()

    try:
        signal.signal(signal.SIGINT, _stop)
        signal.signal(signal.SIGTERM, _stop)
    except (ValueError, OSError):
        pass

    log.info("YiDuan Telegram bot 已启动（白名单 %s 人；Ctrl+C 退出）", len(settings.allowed_users))
    while not stop.is_set():
        stop.wait(1)
    store.close()
    log.info("已停止")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="yiduan", description="YiDuan（高岛流略筮法）Telegram bot")
    parser.add_argument("--check", action="store_true", help="自检后退出")
    parser.add_argument("--verbose", action="store_true", help="调试日志")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    setup_logging(settings.runtime_dir, args.verbose)

    if args.check:
        return run_check(settings)
    if not settings.bot_token:
        log.error("缺少 YIDUAN_BOT_TOKEN：在 YiDuan/.env 配置（见 .env.example）")
        return 1
    if not settings.allowed_users:
        log.error("YIDUAN_ALLOWED_USERS 未配置：拒绝启动")
        return 1
    log.info("YiDuan bot v%s 启动中……", __version__)
    return run(settings)


if __name__ == "__main__":
    raise SystemExit(main())
