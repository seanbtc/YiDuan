"""Telegram（纸飞机）对话流程：占前告 → 确认 → 起卦；斜杠命令 = 工具。

用占规范（高岛流）：至诚、不疑不占、不义不占、一事一占、初筮告（不重占）、
次数/时辰限制；全部在 `yiduan.usage` 中强制。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

from . import card, engine, notes as notes_mod, review, usage
from .notes import BJT, now_iso

HELP_TEXT = """YiDuan · 高岛流略筮法 · 交易决策参考

【起卦】先发「占前告」（三行，或分号分隔）：
占问者：项咏
准备进行：加仓 BTC 多单
占问事项：现在追多是否合适？
→ 回复「确认」起卦（10 分钟内有效）；回复「取消」放弃。

也可用命令：/占 占问者 | 准备进行 | 占问事项
模板命令：/开仓 /持仓 /加仓 /纪律 /风险 /卦 + 占问者 | 准备进行 | 占问事项

【其它命令】
/断辞 <卦名> <爻位|-> <文本>   自录断辞（爻位 1-6；- 表示本卦通断）
/列表 [n]     最近 n 条记录（默认 10）
/看 <记录id>  回看某条记录
/标记 <id> 有用|没用 [备注]
/复盘 [天数]  描述性统计（默认 14 天）
/规则         查看用占规范与今日/本周/本月额度
/模板         查看问题模板
/帮助         本说明

规则：至诚 · 不疑不占 · 不义不占 · 一事一占 · 初筮告（同一事项不重占）
     每日 1 卦 · 每周 3 卦 · 每月 10 卦 · 子时（23:00–01:00）不占
提示：仅作个人决策参考，不构成投资建议；本程序不连接交易系统、不自动下单。"""

MAX_QUESTION = 300
CONFIRM_WORDS = ("确认", "确认起卦", "是", "好", "起卦")
CANCEL_WORDS = ("取消", "算了", "不占了", "否")


class Flows:
    def __init__(self, store, settings, ai_client=None, telegram=None):
        self.store = store
        self.settings = settings
        self.ai_client = ai_client
        self.telegram = telegram
        self.qcfg = card.load_questions(settings.questions_path)
        self.usage = usage.load_rules(settings.usage_rules_path)
        self._alias_map = {}
        for key, tpl in self.qcfg["templates"].items():
            for alias in [key, tpl.get("label")] + list(tpl.get("aliases") or []):
                if alias:
                    self._alias_map[str(alias)] = key

    # ---- pending（占前告待确认） ----
    def _pending_key(self, chat_id) -> str:
        return f"pending_cast:{chat_id}"

    def _load_pending(self, chat_id):
        """返回 (pending dict|None, expired bool)。"""
        raw = self.store.kv_get(self._pending_key(chat_id))
        if not raw:
            return None, False
        try:
            data = json.loads(raw)
            created = datetime.fromisoformat(data.get("created_at"))
            if created.tzinfo is None:
                created = created.replace(tzinfo=BJT)
        except (ValueError, TypeError):
            self._clear_pending(chat_id)
            return None, False
        ttl = int((self.usage.get("time") or {}).get("confirm_ttl_minutes", 10))
        if datetime.now(BJT) - created > timedelta(minutes=ttl):
            self._clear_pending(chat_id)
            return None, True
        return data, False

    def _set_pending(self, chat_id, data: dict) -> None:
        self.store.kv_set(self._pending_key(chat_id), json.dumps(data, ensure_ascii=False))

    def _clear_pending(self, chat_id) -> None:
        self.store.kv_set(self._pending_key(chat_id), "")

    def preamble_help(self) -> str:
        caster = self.settings.caster_default or "（你的名字）"
        return (
            "请先按「占前告」格式发送（三行，或分号分隔）：\n"
            f"占问者：{caster}\n"
            "准备进行：加仓 BTC 多单\n"
            "占问事项：现在追多是否合适？\n\n"
            "也可用命令：/占 占问者 | 准备进行 | 占问事项\n"
            "模板命令：/开仓 占问者 | 准备进行 | 占问事项（另有 /持仓 /加仓 /纪律 /风险 /卦）\n\n"
            "规则：至诚 · 不疑不占 · 不义不占 · 一事一占 · 同一事项不重占（初筮告）· "
            "每日 1 卦 / 每周 3 卦 / 每月 10 卦 · 子时（23:00–01:00）不占。\n"
            "发送占前告后回复「确认」起卦；/规则 查看完整规范；/帮助 查看全部命令。"
        )

    # ---- entry ----
    def handle(self, chat_id, user_id, text: str) -> list[str]:
        text = str(text or "").strip()
        if not text:
            return ["请发送占前告，或 /帮助 查看用法。"]

        pending, expired = self._load_pending(chat_id)
        if text in CONFIRM_WORDS:
            if pending:
                self._clear_pending(chat_id)
                return self._do_cast(chat_id, user_id, pending["template"], pending["matter"],
                                     caster=pending["caster"], intent=pending["intent"])
            if expired:
                return ["占前告已过期（超过确认时限），请重新发送占前告。"]
            return [self.preamble_help()]
        if text in CANCEL_WORDS:
            if pending:
                self._clear_pending(chat_id)
                return ["已取消本次起卦。"]
            return ["当前没有待确认的占前告。"]
        if pending:
            self._clear_pending(chat_id)  # 新消息覆盖旧占前告

        if text.startswith("/"):
            return self._handle_command(chat_id, user_id, text)
        fields = usage.parse_preamble(text)
        if fields:
            return self._prepare_cast(chat_id, fields)
        return [self.preamble_help()]

    # ---- commands ----
    def _handle_command(self, chat_id, user_id, text: str) -> list[str]:
        parts = text.split(maxsplit=1)
        cmd = parts[0].split("@")[0]
        arg = parts[1].strip() if len(parts) > 1 else ""
        name = cmd[1:]

        if name in ("start", "帮助", "help", "h"):
            return [HELP_TEXT]
        if name == "规则":
            return [usage.format_rules(self.usage, usage.limits_status(self.store, self.usage))]
        if name == "模板":
            return [card.list_templates(self.qcfg)]
        if name == "断辞":
            return self._cmd_note(arg)
        if name == "列表":
            return self._cmd_list(arg)
        if name == "看":
            return self._cmd_show(arg)
        if name == "标记":
            return self._cmd_mark(arg)
        if name == "复盘":
            return self._cmd_review(arg)
        if name == "占":
            return self._cmd_pipe_cast(chat_id, arg, None)
        if name in self._alias_map:
            return self._cmd_pipe_cast(chat_id, arg, self._alias_map[name])
        return [f"未知命令 {cmd}。发 /帮助 查看用法。"]

    def _cmd_pipe_cast(self, chat_id, arg: str, template_key) -> list[str]:
        bits = usage.parse_pipe_fields(arg)
        if len(bits) != 3 or not all(bits):
            tpl_hint = ""
            if template_key:
                tpl = self.qcfg["templates"][template_key]
                tpl_hint = f"（模板：{tpl.get('label')}）"
            return [f"用法：/占 占问者 | 准备进行 | 占问事项{tpl_hint}\n\n" + self.preamble_help()]
        return self._prepare_cast(
            chat_id, {"caster": bits[0], "intent": bits[1], "matter": bits[2]},
            template_key=template_key,
        )

    def _prepare_cast(self, chat_id, fields: dict, template_key=None) -> list[str]:
        caster = str(fields.get("caster") or "").strip()
        intent = str(fields.get("intent") or "").strip()
        matter = str(fields.get("matter") or "").strip()
        tpl_raw = template_key or fields.get("template") or self.qcfg.get("default", "free")
        try:
            tkey, tpl = card.resolve_template(self.qcfg, tpl_raw)
        except ValueError as exc:
            return [f"模板错误：{exc}"]
        missing = [
            label for key, label in (("caster", "占问者"), ("intent", "准备进行"), ("matter", "占问事项"))
            if not str(fields.get(key) or "").strip()
        ]
        if missing:
            return [f"占前告不完整：缺少「{'、'.join(missing)}」。\n\n" + self.preamble_help()]
        try:
            usage.check_allowed(self.store, self.usage, caster, intent, matter)
        except usage.CastRefused as exc:
            return [f"【不予起卦】{exc.message}"]

        ttl = int((self.usage.get("time") or {}).get("confirm_ttl_minutes", 10))
        self._set_pending(chat_id, {
            "caster": caster, "intent": intent, "matter": matter,
            "template": tkey, "created_at": now_iso(),
        })
        t = self.usage.get("time") or {}
        qh = t.get("quiet_hours")
        quiet = f"{int(qh[0]):02d}:00–{int(qh[1]):02d}:00" if qh else "关闭"
        return [
            "【占前告 · 待确认】\n"
            f"占问者：{caster}\n"
            f"准备进行：{intent}\n"
            f"占问事项：{matter}\n"
            f"模板：{tkey}（{tpl.get('label')}）\n\n"
            f"规则：每日 {t.get('daily_max')} 卦 / 每周 {t.get('weekly_max')} 卦 / 每月 {t.get('monthly_max')} 卦；"
            f"同一事项不重占；子时（{quiet}）不占。\n"
            f"请静心片刻，回复「确认」起卦（{ttl} 分钟内有效）；回复「取消」放弃。"
        ]

    def _cmd_note(self, arg: str) -> list[str]:
        bits = arg.split(maxsplit=2)
        if len(bits) < 3:
            return ["用法：/断辞 <卦名> <爻位|-> <文本>\n例：/断辞 乾为天 5 九五：飞龙在天，利见大人。\n（爻位 1-6；- 表示本卦通断）"]
        gua, line_token, body = bits
        try:
            note = notes_mod.add_note(self.settings.notes_path, gua, line_token, body)
        except ValueError as exc:
            return [f"添加失败：{exc}"]
        line = "通断" if note["moving_line"] is None else f"第{note['moving_line']}爻"
        return [f"已记录自录断辞 {note['note_id']}：{note['ben_gua']} · {line} · {note['text'][:60]}"]

    def _cmd_list(self, arg: str) -> list[str]:
        try:
            limit = int(arg) if arg else 10
        except ValueError:
            limit = 10
        rows = self.store.list(limit=limit)
        if not rows:
            return ["（暂无记录）"]
        return ["【最近记录】\n" + "\n".join(card.format_record_line(r) for r in rows)]

    def _cmd_show(self, arg: str) -> list[str]:
        rid = arg.split()[0] if arg else ""
        if not rid:
            return ["用法：/看 <记录id>"]
        try:
            rec = self.store.get(rid)
        except ValueError as exc:
            return [str(exc)]
        if rec is None:
            return [f"未找到记录：{rid}"]
        tpl = self.qcfg["templates"].get(rec.get("template"), {})
        return [card.render_card(rec, tpl)]

    def _cmd_mark(self, arg: str) -> list[str]:
        bits = arg.split(maxsplit=2)
        if len(bits) < 2:
            return ["用法：/标记 <记录id> 有用|没用 [备注]"]
        rid, mark = bits[0], bits[1]
        note = bits[2] if len(bits) > 2 else None
        if mark not in ("有用", "没用", "yes", "no", "y", "n"):
            return ["标记只能是：有用 / 没用"]
        try:
            rec = self.store.mark(rid, helpful=mark, note=note)
        except ValueError as exc:
            return [str(exc)]
        return [f"已标记 {rec['record_id']}：{rec.get('user_mark')}" + (f"（{note}）" if note else "")]

    def _cmd_review(self, arg: str) -> list[str]:
        days = 14
        if arg:
            try:
                days = max(1, int(arg))
            except ValueError:
                return ["用法：/复盘 [天数]"]
        data = review.build_review(self.store, since_days=days)
        return [review.format_review(data)]

    # ---- cast ----
    def _do_cast(self, chat_id, user_id, template_key: str, question: str,
                 caster: str = "", intent: str = "") -> list[str]:
        try:
            result = engine.cast_session(
                self.store, self.settings, question, template=template_key,
                source="telegram", chat_id=chat_id, user_id=user_id,
                ai_client=self.ai_client, caster=caster, intent=intent,
            )
        except usage.CastRefused as exc:
            return [f"【不予起卦】{exc.message}"]
        except ValueError as exc:
            return [f"起卦失败：{exc}"]
        return [result["card"]]
