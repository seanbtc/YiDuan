#!/usr/bin/env python3
"""YiDuan CLI（本地/调试用；日常主入口是 Telegram bot `python3 -m yiduan.main`）。

子命令：cast / notes / list / show / mark / review / doctor
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from yiduan import __version__, ai, card, casting, engine, modes, notes as notes_mod, precheck, review, usage  # noqa: E402
from yiduan.config import Settings  # noqa: E402
from yiduan.record import RecordStore  # noqa: E402


def _store(settings: Settings) -> RecordStore:
    return RecordStore(settings.db_path, settings.jsonl_path)


def cmd_cast(args, settings: Settings) -> int:
    store = _store(settings)
    try:
        seed = args.seed
        left_counts = None
        if args.left_counts:
            left_counts = [int(x) for x in args.left_counts.split(",")]
        use_ai = False if args.no_ai else None
        caster = args.caster if args.caster is not None else settings.caster_default
        if not str(args.intent or "").strip():
            print("错误：必须提供 --intent（准备进行，例如：加仓 BTC 多单）", file=sys.stderr)
            return 2
        result = engine.cast_session(
            store, settings, args.question, template=args.template, seed=seed,
            left_counts=left_counts, use_ai=use_ai, source="cli",
            caster=caster, intent=args.intent, status=args.status, mode=args.mode,
        )
    except usage.CastRefused as exc:
        print(f"【不予起卦】{exc.message}", file=sys.stderr)
        return 3
    except ValueError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    finally:
        store.close()
    if args.json:
        print(json.dumps(result["record"], ensure_ascii=False, indent=2))
    else:
        print(result["card"])
    return 0


def cmd_notes(args, settings: Settings) -> int:
    if args.notes_cmd == "add":
        try:
            note = notes_mod.add_note(
                settings.notes_path, args.gua, args.line, args.text, tags=args.tags,
            )
        except ValueError as exc:
            print(f"错误：{exc}", file=sys.stderr)
            return 2
        print(json.dumps(note, ensure_ascii=False))
        return 0
    if args.notes_cmd == "list":
        notes = notes_mod.load_notes(settings.notes_path)
        if args.gua:
            gua = notes_mod.hexagram.resolve_name(args.gua)
            notes = [n for n in notes if n.get("ben_gua") == gua]
        print(notes_mod.format_notes_list(notes[-args.limit:] if args.limit else notes))
        return 0
    return 1


def cmd_list(args, settings: Settings) -> int:
    store = _store(settings)
    try:
        rows = store.list(limit=args.limit)
    finally:
        store.close()
    if not rows:
        print("（暂无记录）")
        return 0
    for r in rows:
        print(card.format_record_line(r))
    return 0


def cmd_show(args, settings: Settings) -> int:
    store = _store(settings)
    try:
        try:
            rec = store.get(args.record_id)
        except ValueError as exc:
            print(f"错误：{exc}", file=sys.stderr)
            return 2
        if rec is None:
            print(f"未找到记录：{args.record_id}", file=sys.stderr)
            return 1
        qcfg = card.load_questions(settings.questions_path)
        tpl = qcfg["templates"].get(rec.get("template"), {})
        print(card.render_card(rec, tpl))
        return 0
    finally:
        store.close()


def cmd_mark(args, settings: Settings) -> int:
    store = _store(settings)
    try:
        rec = store.mark(args.record_id, helpful=args.helpful, note=args.note)
    except ValueError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    finally:
        store.close()
    print(f"已标记 {rec['record_id']}：{rec.get('user_mark')}" + (f"（{args.note}）" if args.note else ""))
    return 0


def cmd_review(args, settings: Settings) -> int:
    days = None
    if args.since:
        raw = args.since.strip().lower()
        if raw.endswith("d"):
            raw = raw[:-1]
        try:
            days = float(raw)
        except ValueError:
            print("错误：--since 形如 14d", file=sys.stderr)
            return 2
    store = _store(settings)
    try:
        data = review.build_review(store, since_days=days)
    finally:
        store.close()
    print(review.format_review(data))
    return 0


def cmd_precheck(args, settings: Settings) -> int:
    caster = args.caster if args.caster is not None else settings.caster_default
    res = precheck.pre_review(args.text, caster_default=caster, settings=settings)
    if res.get("status") == "refused":
        print(f"【不予起卦】{res.get('error') or '不符合用占规范'}", file=sys.stderr)
        return 1
    draft = res.get("draft") or {}
    print(f"status: {res.get('status')} · model: {res.get('model') or '-'} · "
          f"latency: {res.get('latency_ms')}ms")
    if draft:
        try:
            mi = modes.info(draft.get("mode") or "", modes.load())
            print(f"模式：{mi['label']}（{mi['key']}）")
        except ValueError:
            pass
        print(f"占问者：{draft.get('caster') or '（缺）'}")
        print(f"准备进行：{draft.get('intent') or '（缺）'}")
        print(f"占问事项：{draft.get('matter') or '（缺）'}")
        if draft.get("status"):
            print(f"现状：{draft['status']}")
    issues = res.get("issues") or []
    print("预审提示：")
    for issue in issues:
        print(f"- {issue}")
    if not issues:
        print("- 无")
    if res.get("note"):
        print(f"说明：{res['note']}")
    if res.get("error"):
        print(f"错误：{res['error']}", file=sys.stderr)
    print("（仅草稿，未起卦；请核对后按占前告发送并确认）")
    return 0 if res.get("status") == "ok" else 1


def cmd_rules(args, settings: Settings) -> int:
    urules = usage.load_rules(settings.usage_rules_path)
    store = _store(settings)
    try:
        status = usage.limits_status(store, urules)
    finally:
        store.close()
    print(usage.format_rules(urules, status))
    return 0


def cmd_doctor(args, settings: Settings) -> int:
    ok = True
    print(f"YiDuan v{__version__} · doctor")
    print(f"base_dir: {settings.base_dir}")
    print(f"db: {settings.db_path}")
    print(f"notes: {settings.notes_path}")
    print(f"caster_default: {settings.caster_default or '（未配置）'}")
    try:
        rules = casting.load_rules(settings.rules_path)
        print(f"rules: {rules['version']} · sha256 {casting.rules_sha256(rules)[:16]}…")
    except Exception as exc:  # noqa: BLE001
        print(f"rules: FAIL {exc}")
        ok = False
    try:
        urules = usage.load_rules(settings.usage_rules_path)
        t = urules.get("time") or {}
        print(f"usage_rules: {urules['version']} · sha256 {usage.rules_sha256(urules)[:16]}… · "
              f"每日 {t.get('daily_max')} / 每周 {t.get('weekly_max')} / 每月 {t.get('monthly_max')}")
    except Exception as exc:  # noqa: BLE001
        print(f"usage_rules: FAIL {exc}")
        ok = False
    try:
        mcfg = modes.load()
        print(f"modes: {mcfg['version']} · {len(mcfg['modes'])} 个（{modes.list_text(mcfg)}）")
    except Exception as exc:  # noqa: BLE001
        print(f"modes: FAIL {exc}")
        ok = False
    try:
        notes = notes_mod.load_notes(settings.notes_path)
        print(f"notes: {len(notes)} 条")
    except Exception as exc:  # noqa: BLE001
        print(f"notes: FAIL {exc}")
        ok = False
    try:
        store = _store(settings)
        n = len(store.list(limit=1))
        store.close()
        print(f"db: OK（最近记录存在: {bool(n)}）")
    except Exception as exc:  # noqa: BLE001
        print(f"db: FAIL {exc}")
        ok = False
    ai_cfg = ai.load_ai_config(settings.ai_config_path)
    provider = settings.ai_provider or ai.resolve_provider(ai_cfg)
    print(f"ai_provider: {provider}（环境变量 YIDUAN_AI_PROVIDER 优先；aiservice|local|auto）")
    if provider in ("aiservice", "auto"):
        h = ai.health(ai_cfg)
        if h.get("ok"):
            print(f"AIService: OK {h.get('endpoint')}")
        else:
            print(f"AIService: 不可达 {h.get('endpoint')}（{str(h.get('error'))[:100]}）")
            print("  启动：python3 AIService/aiserver.py --config ~/.config/bot/aiservice.json")
            if provider == "aiservice":
                print("  正式解读依赖 AIService（未启动时仅回退模板卡）")
                ok = False
    if provider in ("local", "auto") or settings.pre_review_enabled:
        lh = ai.local_health(ai_cfg)
        if lh.get("ok"):
            print(f"LocalModel(Bonsai): 运行中 {lh.get('endpoint')}")
        else:
            print(f"LocalModel(Bonsai): 未运行 {lh.get('endpoint')}（预审/本地解读首次调用会自动启动，约 20s）")
    print(f"ai_enabled: {settings.ai_enabled} · pre_review_enabled: {settings.pre_review_enabled}")
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="yiduan", description="YiDuan（高岛流略筮法）CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("cast", help="起卦（须占前告字段：--caster/--intent/-q；默认走 AIService）")
    c.add_argument("-q", "--question", "--matter", dest="question", required=True)
    c.add_argument("--caster", default=None, help="占问者（默认取 YIDUAN_CASTER）")
    c.add_argument("--intent", required=True, help="准备进行（如：加仓 BTC 多单）")
    c.add_argument("--status", default="", help="现状（可选，事实摘要 ≤120 字，如：持有 BTC 多单、浮盈中、未破规则）")
    c.add_argument("--mode", default=None, help="模式（交易/抉择/事业/关系/出行/学习；默认 交易）")
    c.add_argument("-t", "--template", default="free")
    c.add_argument("--seed", default=None)
    c.add_argument("--left-counts", default=None, help="调试/向量：三变左束本数，如 8,16,6")
    c.add_argument("--no-ai", action="store_true")
    c.add_argument("--json", action="store_true")
    c.set_defaults(func=cmd_cast)

    n = sub.add_parser("notes", help="自录断辞")
    nsub = n.add_subparsers(dest="notes_cmd", required=True)
    na = nsub.add_parser("add")
    na.add_argument("--gua", required=True)
    na.add_argument("--line", default="-", help="1-6 或 -（通断）")
    na.add_argument("--text", required=True)
    na.add_argument("--tags", default="")
    na.set_defaults(func=cmd_notes)
    nl = nsub.add_parser("list")
    nl.add_argument("--gua", default=None)
    nl.add_argument("--limit", type=int, default=50)
    nl.set_defaults(func=cmd_notes)

    l = sub.add_parser("list", help="最近记录")
    l.add_argument("--limit", type=int, default=10)
    l.set_defaults(func=cmd_list)

    s = sub.add_parser("show", help="回看记录")
    s.add_argument("record_id")
    s.set_defaults(func=cmd_show)

    m = sub.add_parser("mark", help="标记记录")
    m.add_argument("record_id")
    m.add_argument("--helpful", required=True, choices=["yes", "no", "有用", "没用"])
    m.add_argument("--note", default=None)
    m.set_defaults(func=cmd_mark)

    r = sub.add_parser("review", help="复盘（描述统计）")
    r.add_argument("--since", default=None, help="如 14d")
    r.set_defaults(func=cmd_review)

    pc = sub.add_parser("precheck", help="本地模型预审/整理自然语言 → 占前告草稿（不调网络 API）")
    pc.add_argument("text")
    pc.add_argument("--caster", default=None)
    pc.set_defaults(func=cmd_precheck)

    ru = sub.add_parser("rules", help="查看用占规范与当前额度")
    ru.set_defaults(func=cmd_rules)

    d = sub.add_parser("doctor", help="自检")
    d.set_defaults(func=cmd_doctor)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings.from_env()
    return args.func(args, settings)


if __name__ == "__main__":
    raise SystemExit(main())
