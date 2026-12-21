# YiDuan · 高岛流略筮法 · 交易决策参考

> 独立的个人决策辅助程序：**占前告 → 确认 → 起卦（高岛流略筮法）→ 自录断辞 → AI 解读 → 留痕复盘**。
> 状态：**v1.0.0（封存定版，2026-12-21）**；**只读、无下单能力、不连接交易系统**；仅作个人决策参考，不构成投资建议。
> 用占规范（强制）：**占前告（可选「现状」事实行）· 一事一占 · 初筮告（同一事项不重占）· 每日 1 / 每周 3 / 每月 10 卦 · 子时不占 · 确认起卦**（见 [docs/RULES.md](docs/RULES.md)）。
> AI 分工（ADR-0004）：**本地 Bonsai 2 27B 只做占前预审/整理草稿**（不调网络 API）；**正式解读走 API（本机 AIService → deepseek-flash）**。

## 定位与红线

- **不是交易信号源**：不连接 TradeSync / BStrategy / AutoDCA / 交易所 API；无下单/撤单/改仓位/改参数能力；不自动下单。
- **不宣称预测能力**：`review` 只做描述统计（次数/分布/自评标记），不计算胜率/准确率，不构成收益结论。
- **AI 只做解释**：走本机 AIService；输出经 JSON 白名单 + 禁词校验，违规回退为「卦象 + 模板问题」；不得给具体交易指令/收益承诺。
- **不编造原文**：唯一可引用的「原文」是你自己的**自录断辞**（`data/notes.jsonl`）；无命中时 AI 必须声明按卦象象意解读。
- **交互方式**：Telegram（纸飞机）对话；交互层复用自已废弃的 `~/Developer/life/relationships`（`telegram_client.py` + 轮询/白名单模式）。旧 relationships bot 不再使用。

## 快速开始

```bash
cd ~/Developer/investment/YiDuan
uv venv .venv && uv pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env && chmod 600 .env   # 填 YIDUAN_BOT_TOKEN / YIDUAN_ALLOWED_USERS

# 1) 启动本机 AIService（仅本机消费者需要时手动起；AI 解读依赖它）
python3 ~/Developer/investment/AIService/aiserver.py --config ~/.config/bot/aiservice.json

# 2) 自检（规则/模板/断辞/DB/AIService/Telegram）
.venv/bin/python -m yiduan.main --check

# 3) 启动 Telegram bot（手动；无常驻自启）
.venv/bin/python -m yiduan.main
```

Telegram 里先发「占前告」三行（占问者 / 准备进行 / 占问事项）→ 回复「确认」起卦；命令见 `/帮助`（也见 [docs/USAGE.md](docs/USAGE.md) 与 [docs/RULES.md](docs/RULES.md)）。

### 本地 CLI（调试/离线可用）

```bash
.venv/bin/python run.py doctor
.venv/bin/python run.py rules
.venv/bin/python run.py cast -q "现在追多合适吗？" --caster 项咏 --intent "加仓 BTC 多单" --status "持有 BTC 多单、浮盈中" -t open_timing
.venv/bin/python run.py cast -q "现在追多合适吗？" --intent "加仓 BTC 多单" --no-ai --seed 42
.venv/bin/python run.py notes add --gua 乾为天 --line 5 --text "九五：飞龙在天，利见大人。" --tags 高位,追涨
.venv/bin/python run.py notes list
.venv/bin/python run.py list --limit 10
.venv/bin/python run.py show <record_id>
.venv/bin/python run.py mark <record_id> --helpful yes --note "提醒我别追高"
.venv/bin/python run.py review --since 14d
```

## 测试

```bash
.venv/bin/python -m pytest -q          # 117 passed
```

## AI 分工（ADR-0004）

- **本地预审（不调网络 API）**：`YIDUAN_PRE_REVIEW=1` → 口语问题（纯文本问题 / `/整理` / `/开仓 自然语言`）先用本机 Bonsai 整理成「占前告草稿」+ 规则预审（`yiduan/precheck.py`）；**确定性规则仍为权威，草稿需你回复「确认」才起卦**。
- **正式解读（API）**：`YIDUAN_AI_PROVIDER=aiservice`（`.env` 默认）→ 本机 AIService `127.0.0.1:5010`（DeepSeek `deepseek-flash`，约 6–7s）；AIService 需手动启动：`python3 AIService/aiserver.py --config ~/.config/bot/aiservice.json`；不可达时回退模板卡。
- 可选：`YIDUAN_AI_PROVIDER=local`（完全离线解读；评估见 `docs/EVAL-local-vs-api.md`）或 `auto`（API 失败回落本地）。
- 本地 27B 质量提示：解读能力不如云端稳（明显小错约 2/9、时延 ~63s），因此只用于预审；卦象/六爻/自录断辞始终以程序为准。

## 目录

```
YiDuan/
  run.py                      # CLI 入口（cast/notes/list/show/mark/review/doctor）
  yiduan/
    hexagram.py               # 八卦/六十四卦/爻题
    casting.py                # 高岛流略筮法（规则冻结 + 固定向量）
    usage.py                  # 用占规范（占前告/一事一占/初筮告/次数/子时）
    precheck.py               # 本地模型预审/整理占前告草稿（不调网络 API）
    notes.py                  # 自录断辞（append-only JSONL）
    record.py                 # 记录（SQLite + JSONL 镜像；kv offset）
    ai.py                     # AI 解读（aiservice / local Bonsai / auto）+ 合规校验 + 降级
    card.py                   # 模板配置 + 决策参考卡渲染
    engine.py                 # 起卦会话（CLI / Telegram 共用）
    review.py                 # 描述性复盘
    config.py                 # .env / 路径 / 设置
    telegram_client.py        # Telegram Bot API 客户端（复用 relationships 交互 API）
    flows.py                  # 对话流程（自然语言 = 占问；斜杠命令 = 工具）
    main.py                   # 轮询服务 + --check 自检
  config/{casting_rules.v1.json, usage_rules.v1.json, questions.json, ai.json}
  data/notes.jsonl            # 自录断辞（你自己的文字；入库版本化）
  runtime/                    # gitignored：records.db / records.jsonl / bot.log
  docs/                       # RULES / CASTING / USAGE / STATE / DEVLOG / EVAL / DECISIONS + ADR-0001~0006
  tests/                      # 117 项单测
  CHANGELOG.md
```

## 文档入口

| 文档 | 用途 |
|---|---|
| [docs/RULES.md](docs/RULES.md) | **用占规范与限制**（占前告/一事一占/初筮告/时辰/次数/确认/拒绝情形/配置） |
| [docs/CASTING.md](docs/CASTING.md) | 略筮法规格（v1 冻结、固定向量、手算校验） |
| [docs/USAGE.md](docs/USAGE.md) | 怎么用：Telegram 命令 / CLI / 两周试用协议 |
| [docs/EVAL-local-vs-api.md](docs/EVAL-local-vs-api.md) | 本地 Bonsai vs API 输出质量评估（2026-12-21） |
| [CHANGELOG.md](CHANGELOG.md) | 版本记录（v1.0.0 封存定版） |
| [docs/STATE.md](docs/STATE.md) | 当前状态 / 下一步 / 遗留 |
| [docs/DEVLOG.md](docs/DEVLOG.md) | 开发日志 |
| [docs/DECISIONS.md](docs/DECISIONS.md) · [ADR-0001](docs/DECISIONS/ADR-0001.md) | 决策记录 |
