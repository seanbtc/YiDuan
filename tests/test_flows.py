from __future__ import annotations

import json
from datetime import datetime, timedelta

from conftest import FakeAIClient, ai_ok_response

from yiduan.flows import Flows
from yiduan.notes import BJT

PREAMBLE = "占问者：项咏\n准备进行：加仓 BTC 多单\n占问事项：现在追多合适吗？"


def _flows(settings, store, ai_client=None):
    return Flows(store, settings, ai_client=ai_client)


def test_plain_text_guides_to_preamble(settings, store):
    flows = _flows(settings, store)
    replies = flows.handle("1001", "u1", "现在追多合适吗？")
    assert "占前告" in replies[0] and "占问者" in replies[0]
    assert store.list(limit=5) == []


def test_preamble_confirm_cast(settings, store):
    flows = _flows(settings, store)
    replies = flows.handle("1001", "u1", PREAMBLE)
    assert "【占前告 · 待确认】" in replies[0] and "占问者：项咏" in replies[0]
    assert "回复「确认」起卦" in replies[0]
    assert store.list(limit=5) == []  # 尚未起卦
    cast = flows.handle("1001", "u1", "确认")
    assert "【YiDuan · 决策参考】" in cast[0]
    assert "【占前告】占问者：项咏；准备进行：加仓 BTC 多单" in cast[0]
    rec = store.list(limit=1)[0]
    assert rec["source"] == "telegram" and rec["chat_id"] == "1001" and rec["user_id"] == "u1"
    assert rec["caster"] == "项咏" and rec["intent"] == "加仓 BTC 多单"
    assert rec["matter"] == "现在追多合适吗？" and rec["template"] == "free"
    # 确认后 pending 清空
    again = flows.handle("1001", "u1", "确认")
    assert "占前告" in again[0] and len(store.list(limit=5)) == 1


def test_preamble_cancel_and_override(settings, store):
    flows = _flows(settings, store)
    flows.handle("1", "u", PREAMBLE)
    assert "已取消" in flows.handle("1", "u", "取消")[0]
    assert store.list(limit=5) == []
    assert "没有待确认" in flows.handle("1", "u", "取消")[0]
    # 新消息覆盖旧 pending
    flows.handle("1", "u", PREAMBLE)
    flows.handle("1", "u", "占问者：项咏\n准备进行：减仓\n占问事项：要不要先减一半？")
    assert "要不要先减一半？" in flows.handle("1", "u", "确认")[0]
    assert store.list(limit=1)[0]["matter"] == "要不要先减一半？"


def test_preamble_expired(settings, store):
    flows = _flows(settings, store)
    old = (datetime.now(BJT) - timedelta(minutes=30)).isoformat(timespec="seconds")
    store.kv_set("pending_cast:1", json.dumps({
        "caster": "项咏", "intent": "加仓", "matter": "现在追多合适吗？",
        "template": "free", "created_at": old,
    }, ensure_ascii=False))
    reply = flows.handle("1", "u", "确认")[0]
    assert "过期" in reply and store.list(limit=5) == []


def test_preamble_incomplete(settings, store):
    flows = _flows(settings, store)
    reply = flows.handle("1", "u", "占问者：项咏\n准备进行：加仓")[0]
    assert "不完整" in reply and "占问事项" in reply


def test_pipe_commands(settings, store):
    flows = _flows(settings, store)
    usage_reply = flows.handle("1", "u", "/开仓 项咏 | 加仓 BTC |")[0]
    assert "用法" in usage_reply
    prep = flows.handle("1", "u", "/开仓 项咏 | 加仓 BTC 多单 | 现在追多合适吗？")[0]
    assert "待确认" in prep and "open_timing" in prep
    cast = flows.handle("1", "u", "确认")[0]
    assert "模板：open_timing（开仓时机）" in cast
    rec = store.list(limit=1)[0]
    assert rec["template"] == "open_timing" and rec["caster"] == "项咏"
    prep2 = flows.handle("1", "u", "/占 项咏｜减仓｜要不要先减一半？")[0]
    assert "待确认" in prep2
    cast2 = flows.handle("1", "u", "确认")[0]
    assert "要不要先减一半？" in cast2


def test_one_matter_and_banned_topic(settings, store):
    flows = _flows(settings, store)
    r1 = flows.handle("1", "u", "占问者：项咏\n准备进行：加仓\n占问事项：追多吗？还是再等等？")[0]
    assert "不予起卦" in r1 and "一事一占" in r1
    r2 = flows.handle("1", "u", "占问者：项咏\n准备进行：梭哈一把\n占问事项：现在追多合适吗？")[0]
    assert "不予起卦" in r2 and "不义不占" in r2
    assert store.list(limit=5) == []


def test_preamble_with_template_label(settings, store):
    flows = _flows(settings, store)
    prep = flows.handle("1", "u", "占问者：项咏\n准备进行：加仓\n占问事项：现在追多合适吗？\n模板：纪律")[0]
    assert "discipline（纪律检查）" in prep
    assert "模板：discipline（纪律检查）" in flows.handle("1", "u", "确认")[0]


def test_with_ai(settings, store):
    settings.ai_enabled = True
    cli = FakeAIClient(ai_ok_response())
    flows = _flows(settings, store, ai_client=cli)
    flows.handle("1", "u", PREAMBLE)
    replies = flows.handle("1", "u", "确认")
    assert "AI 解读" in replies[0] and "倾向：宜守" in replies[0]
    assert len(cli.calls) == 1


def test_pre_review_draft_flow(settings, store):
    settings.pre_review_enabled = True
    draft = {"status": "ok", "model": "bonsai-2-27b", "latency_ms": 1200,
             "draft": {"caster": "项咏", "intent": "加仓 BTC 多单", "matter": "现在追多是否合宜？"},
             "issues": ["规则预审：含涨跌预测"], "note": "已合并为一问", "error": ""}
    flows = Flows(store, settings, pre_review_fn=lambda text: draft)
    reply = flows.handle("1", "u", "我想追多，能涨到 12 万吗？")[0]
    assert "【占前告草稿 · 本地预审】" in reply and "现在追多是否合宜？" in reply
    assert "规则预审" in reply and "含涨跌预测" in reply and "确认" in reply
    assert store.list(limit=5) == []
    cast = flows.handle("1", "u", "确认")[0]
    assert "【YiDuan · 决策参考】" in cast
    rec = store.list(limit=1)[0]
    assert rec["matter"] == "现在追多是否合宜？" and rec["intent"] == "加仓 BTC 多单"
    assert rec["source"] == "telegram"


def test_preamble_status_line_and_pipe(settings, store):
    flows = _flows(settings, store)
    text = PREAMBLE + "\n现状：持有 BTC 多单、浮盈中、未破规则"
    prep = flows.handle("1", "u", text)[0]
    assert "待确认" in prep and "现状：持有 BTC 多单、浮盈中、未破规则" in prep
    card = flows.handle("1", "u", "确认")[0]
    rec = store.list(limit=1)[0]
    assert rec["status_note"] == "持有 BTC 多单、浮盈中、未破规则"
    assert "现状：持有 BTC 多单、浮盈中、未破规则" in card
    # 命令 4 字段（现状可选）
    prep2 = flows.handle("1", "u", "/占 项咏 | 减仓 | 要不要先减一半？ | 持有 BTC 多单、浮盈中")[0]
    assert "待确认" in prep2 and "现状：持有 BTC 多单、浮盈中" in prep2
    flows.handle("1", "u", "确认")
    assert store.list(limit=1)[0]["status_note"] == "持有 BTC 多单、浮盈中"


def test_pre_review_draft_with_status(settings, store):
    settings.pre_review_enabled = True
    draft = {"status": "ok", "model": "bonsai-2-27b", "latency_ms": 1200,
             "draft": {"caster": "项咏", "intent": "加仓 BTC 多单", "matter": "现在追多是否合宜？",
                       "status": "持有 BTC 多单、浮盈中"},
             "issues": [], "note": "", "error": ""}
    flows = Flows(store, settings, pre_review_fn=lambda text: draft)
    reply = flows.handle("1", "u", "我持有 BTC 多单浮盈中，现在追多合适吗？")[0]
    assert "占前告草稿" in reply and "现状：持有 BTC 多单、浮盈中" in reply
    flows.handle("1", "u", "确认")
    assert store.list(limit=1)[0]["status_note"] == "持有 BTC 多单、浮盈中"


def test_pre_review_refused_banned_in_flows(settings, store):
    settings.pre_review_enabled = True
    refused = {"status": "refused", "draft": {}, "issues": ["规则预审：含「梭哈」"],
               "note": "", "error": "含「梭哈」：属戏占/不义/非正之事，按「不诚不占、不疑不占、不义不占」不予起卦。"}
    flows = Flows(store, settings, pre_review_fn=lambda text: refused)
    reply = flows.handle("1", "u", "我想梭哈一把合适吗？")[0]
    assert "不予起卦" in reply and "不义不占" in reply
    assert store.list(limit=5) == []


def test_pre_review_incomplete_and_unavailable(settings, store):
    settings.pre_review_enabled = True
    inc = {"status": "incomplete", "draft": {"caster": "项咏", "intent": "", "matter": ""},
           "issues": [], "note": "", "error": "缺要素"}
    flows = Flows(store, settings, pre_review_fn=lambda text: inc)
    reply = flows.handle("1", "u", "这合适吗？")[0]
    assert "不完整" in reply and "占前告" in reply
    unavailable = {"status": "unavailable", "draft": {}, "issues": [], "note": "",
                   "error": "Bonsai 未启动"}
    flows2 = Flows(store, settings, pre_review_fn=lambda text: unavailable)
    reply2 = flows2.handle("1", "u", "这合适吗？")[0]
    assert "未能完成" in reply2 and "占前告" in reply2


def test_pre_review_refused_by_rules(settings, store):
    settings.pre_review_enabled = True
    draft = {"status": "ok", "model": "bonsai", "latency_ms": 10,
             "draft": {"caster": "项咏", "intent": "梭哈一把", "matter": "现在追多是否合宜？"},
             "issues": [], "note": "", "error": ""}
    flows = Flows(store, settings, pre_review_fn=lambda text: draft)
    reply = flows.handle("1", "u", "梭哈一把行吗？")[0]
    assert "不予起卦" in reply and "不义不占" in reply
    assert store.list(limit=5) == []


def test_slash_organize_and_template_plain_text(settings, store):
    settings.pre_review_enabled = True
    draft = {"status": "ok", "model": "bonsai", "latency_ms": 10,
             "draft": {"caster": "项咏", "intent": "加仓 BTC 多单", "matter": "现在追多是否合宜？"},
             "issues": [], "note": "", "error": ""}
    flows = Flows(store, settings, pre_review_fn=lambda text: draft)
    assert "本地模型" in flows.handle("1", "u", "/整理")[0]
    assert "占前告草稿" in flows.handle("1", "u", "/整理 我想追多合适吗？")[0]
    flows.handle("1", "u", "取消")
    reply = flows.handle("1", "u", "/开仓 我想追多合适吗？")[0]
    assert "占前告草稿" in reply and "open_timing" in reply
    assert "模板：open_timing（开仓时机）" in flows.handle("1", "u", "确认")[0]


def test_plain_text_pre_review_disabled_guides(settings, store):
    settings.pre_review_enabled = False
    flows = _flows(settings, store)
    reply = flows.handle("1", "u", "现在追多合适吗？")[0]
    assert "占前告" in reply and store.list(limit=5) == []


def test_help_templates_rules(settings, store):
    flows = _flows(settings, store)
    help_text = flows.handle("1", "u", "/帮助")[0]
    assert "占前告" in help_text and "/占" in help_text and "/规则" in help_text
    assert "open_timing" in flows.handle("1", "u", "/模板")[0]
    rules_text = flows.handle("1", "u", "/规则")[0]
    assert "用占规范 v1" in rules_text and "每日 1 卦" in rules_text or "每日 999 卦" in rules_text
    assert "当前：今日" in rules_text
    assert "未知命令" in flows.handle("1", "u", "/xyz")[0]


def test_note_command(settings, store):
    flows = _flows(settings, store)
    assert "用法" in flows.handle("1", "u", "/断辞 乾为天 5")[0]
    reply = flows.handle("1", "u", "/断辞 乾为天 5 九五：飞龙在天，利见大人。高位宜守。")[0]
    assert "已记录自录断辞 n-" in reply
    assert "飞龙在天" in settings.notes_path.read_text(encoding="utf-8")
    assert "添加失败" in flows.handle("1", "u", "/断辞 不存在卦 1 文本")[0]


def test_list_show_mark_review(settings, store):
    flows = _flows(settings, store)
    flows.handle("1", "u", PREAMBLE)
    card = flows.handle("1", "u", "确认")[0]
    rid = card.split("记录：", 1)[1].split("（", 1)[0]
    assert "【最近记录】" in flows.handle("1", "u", "/列表 5")[0]
    shown = flows.handle("1", "u", f"/看 {rid}")[0]
    assert "决策参考" in shown and "【占前告】" in shown
    assert "未找到记录" in flows.handle("1", "u", "/看 nope")[0]
    mark = flows.handle("1", "u", f"/标记 {rid} 有用 提醒我别追高")[0]
    assert "已标记" in mark and "yes" in mark
    assert store.get(rid)["user_note"] == "提醒我别追高"
    assert "标记只能" in flows.handle("1", "u", f"/标记 {rid} 随便")[0]
    rv = flows.handle("1", "u", "/复盘 14")[0]
    assert "复盘" in rv and "描述统计" in rv


def test_preamble_with_mode(settings, store):
    flows = _flows(settings, store)
    text = "模式：事业\n" + PREAMBLE.replace("加仓 BTC 多单", "换一份新工作").replace("现在追多合适吗？", "接受这份新 offer 是否合宜？")
    prep = flows.handle("1", "u", text)[0]
    assert "模式：事业（career）" in prep and "待确认" in prep
    card = flows.handle("1", "u", "确认")[0]
    rec = store.list(limit=1)[0]
    assert rec["mode"] == "career" and rec["preamble"].startswith("模式：事业；")
    assert "模式：事业（career）" in card and "不替代专业意见" in card


def test_pipe_mode_and_unknown_mode(settings, store):
    flows = _flows(settings, store)
    prep = flows.handle("1", "u", "/占 事业 | 项咏 | 换工作 | 现在接受新 offer 是否合宜？")[0]
    assert "模式：事业（career）" in prep
    flows.handle("1", "u", "确认")
    assert store.list(limit=1)[0]["mode"] == "career"
    prep2 = flows.handle("1", "u", "/占 学习 | 项咏 | 报课 | 报这门课是否合宜？ | 每周可投入 8 小时")[0]
    assert "模式：学习（study）" in prep2 and "现状：每周可投入 8 小时" in prep2
    flows.handle("1", "u", "取消")
    bad = flows.handle("1", "u", "/占 模式：玄学 | 项咏 | 换工作 | 现在换工作是否合宜？")[0]
    assert "模式错误" in bad and "可用模式" in bad
    bad2 = flows.handle("1", "u", "/占 玄学 | 项咏 | 换工作 | 现在换工作是否合宜？ | 现状")[0]
    assert "模式错误" in bad2 and "可用模式" in bad2


def test_pre_review_draft_with_mode(settings, store):
    settings.pre_review_enabled = True
    draft = {"status": "ok", "model": "bonsai-2-27b", "latency_ms": 1200,
             "draft": {"mode": "career", "caster": "项咏", "intent": "换一份新工作",
                       "matter": "现在接受这份新 offer 是否合宜？", "status": "现职三年"},
             "issues": [], "note": "", "error": ""}
    flows = Flows(store, settings, pre_review_fn=lambda text: draft)
    reply = flows.handle("1", "u", "我在纠结要不要跳槽，这家新公司值得去吗？")[0]
    assert "模式：事业（career）" in reply
    flows.handle("1", "u", "确认")
    assert store.list(limit=1)[0]["mode"] == "career"
