"""起卦会话：用占规范校验 → 起卦 → 匹配自录断辞 → AI 解读 → 落记录 → 渲染卡片。

CLI 与 Telegram 共用同一入口，保证行为一致（含占前告 / 次数限制 / 不重占）。
"""
from __future__ import annotations

from . import ai, card, casting, modes, notes as notes_mod, usage


def cast_session(store, settings, question: str, template: str = "free", seed=None,
                 left_counts=None, use_ai: bool | None = None, source: str = "cli",
                 chat_id=None, user_id=None, ai_client=None,
                 caster: str | None = None, intent: str | None = None,
                 status: str | None = None, mode: str | None = None) -> dict:
    matter = str(question or "").strip()
    caster_v = str(caster if caster is not None else (settings.caster_default or "")).strip()
    intent_v = str(intent or "").strip()
    status_v = str(status or "").strip()
    mode_raw = str(mode or "").strip()
    try:
        mode_key = modes.resolve(mode_raw) if mode_raw else modes.default_key()
    except modes.UnknownMode as exc:
        raise usage.CastRefused("unknown_mode", str(exc)) from exc
    mode_info = modes.info(mode_key)

    urules = usage.load_rules(settings.usage_rules_path)
    usage.check_allowed(store, urules, caster_v, intent_v, matter, status=status_v, mode=mode_key)  # 不通过抛 CastRefused
    preamble = usage.format_preamble(urules, caster_v, intent_v, matter, status_v,
                                     mode_label=mode_info["label"])

    rules = casting.load_rules(settings.rules_path)
    qcfg = card.load_questions(settings.questions_path)
    tkey, tpl = card.resolve_template(qcfg, template)

    cast_result = casting.cast(seed=seed, left_counts=left_counts, rules=rules)
    all_notes = notes_mod.load_notes(settings.notes_path)
    hits = notes_mod.match_notes(
        all_notes, cast_result["ben_gua"], cast_result["moving_line"], cast_result["change_gua"]
    )

    do_ai = bool(settings.ai_enabled if use_ai is None else use_ai)
    if do_ai:
        ai_cfg = ai.load_ai_config(settings.ai_config_path)
        ai_res = ai.interpret(
            matter, tpl, cast_result, hits, client=ai_client, ai_config=ai_cfg,
            caster=caster_v, intent=intent_v, status=status_v,
            provider=(settings.ai_provider or None), mode=mode_key,
        )
    else:
        ai_res = {
            "status": "disabled", "data": None, "model": None, "usage": None,
            "latency_ms": None, "error": "AI 已关闭", "prompt_hash": None,
        }

    ai_data = ai_res.get("data") if ai_res.get("status") == "ok" else None
    record = {
        "question": matter,
        "template": tkey,
        "template_label": tpl.get("label", ""),
        "mode": mode_key,
        "caster": caster_v,
        "intent": intent_v,
        "matter": matter,
        "status_note": status_v,
        "preamble": preamble,
        "usage_rules_version": urules.get("version"),
        "usage_rules_sha256": usage.rules_sha256(urules),
        "method": cast_result["method"],
        "rules_version": cast_result["rules_version"],
        "rules_sha256": cast_result["rules_sha256"],
        "seed": cast_result["seed"],
        "left_counts": cast_result["left_counts"],
        "upper": cast_result["upper"],
        "lower": cast_result["lower"],
        "moving_line": cast_result["moving_line"],
        "moving_line_title": cast_result["moving_line_title"],
        "ben_gua": cast_result["ben_gua"],
        "change_gua": cast_result["change_gua"],
        "ben_lines": cast_result["ben_lines"],
        "change_lines": cast_result["change_lines"],
        "change_line_title": cast_result["change_line_title"],
        "notes_hit": hits,
        "ai_enabled": do_ai,
        "ai_status": ai_res.get("status"),
        "ai_model": ai_res.get("model"),
        "ai_json": ai_data,
        "ai_error": (ai_res.get("error") or None),
        "ai_usage": ai_res.get("usage"),
        "prompt_hash": ai_res.get("prompt_hash"),
        "latency_ms": ai_res.get("latency_ms"),
        "tendency": (ai_data or {}).get("tendency") if ai_data else None,
        "source": source,
        "chat_id": str(chat_id) if chat_id is not None else None,
        "user_id": str(user_id) if user_id is not None else None,
    }
    rec = store.add(record)
    card_text = card.render_card(rec, tpl)
    return {"record": rec, "ai": ai_res, "notes_hit": hits, "card": card_text}
