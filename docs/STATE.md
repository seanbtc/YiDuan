# 当前状态（2026-12-20 晚 · 含用占规范 v1）

## 阶段

- **v0.1.0 · T0–T7 完成** + **用占规范 v1（ADR-0002）完成**（本地实现 + 单测 + 真实链路冒烟）。
- 已配置 GitHub remote：`git@github.com:seanbtc/YiDuan.git`；提交与推送见收尾记录。
- 未部署服务器；未改其他项目。
- 交互方式：**Telegram（纸飞机）**，复用已废弃 relationships 的交互 API 与 bot token；旧 relationships bot 未运行、未修改。

## 用占规范 v1（强制，详见 `docs/RULES.md`）

- 占前告三要素：**占问者 / 准备进行 / 占问事项**（Telegram 三行或 `/占 占问者 | 准备进行 | 占问事项`）。
- 发送后需回复 **「确认」** 才起卦（10 分钟 TTL；「取消」作废）。
- **一事一占**（占问事项最多 1 个问句）· **不诚/不疑/不义不占**（戏占/赌博/梭哈等关键词拒绝）· **初筮告**（同一事项永不再占）。
- **每日 1 卦 / 每周 3 卦 / 每月 10 卦**（北京时间）· **子时不占（23:00–01:00）**。
- 拒绝不落记录；起卦卡与 AI prompt 均以占前告为准，AI 先复述占前告。
- 配置：`config/usage_rules.v1.json`（v1 冻结；改后跑 `pytest` 与 `run.py doctor`）。

## 怎么用

- 启动（手动）：
  1. `python3 ~/Developer/investment/AIService/aiserver.py --config ~/.config/bot/aiservice.json`
  2. `cd ~/Developer/investment/YiDuan && .venv/bin/python -m yiduan.main`
- Telegram 发占前告 → 「确认」；`/规则` 查看额度；`/帮助` 查看命令；CLI 见 `docs/USAGE.md`。

## 数据/运行态（gitignored）

- `YiDuan/.env`（600）：bot token / 白名单 / `YIDUAN_CASTER=项咏` / AI 开关。
- `YiDuan/runtime/records.db`、`records.jsonl`、`bot.log`、`bot_stdout.log`、`aiservice_smoke.log`。
- `YiDuan/data/notes.jsonl`：自录断辞（用户自己的文字；目前 0 条）。

## 下一步（待用户决定）

1. 试用（按占前告 → 确认 → `/标记` → `/复盘`）。
2. 后续可选：接入系统状态只读快照（DataFeed/AlphaEngine/RegimeTrader）、钉钉通知、Web 页、导入《高岛易断》语料（需来源与授权）。
3. 可选：`Web/system_map.py` 登记 planned 节点（本批未动 Web）。

## 已知遗留

- 本机 AIService 与 bot 是手动启动的后台进程；机器/会话重启后需手动再起。
- `tools/skeleton_check.py` 基线即 exit 1（既有 `sentinel` / `sentinel-um-short` 未登记，与本批无关）。
- bot 仍沿用旧用户名 `@relationshipxy_bot`（换新 bot 只需替换 `.env` 的 `YIDUAN_BOT_TOKEN`）。
- 初筮告为硬约束：同一事项永不再占；若「事变/新事」，请用新的占问事项文字重新发起。
