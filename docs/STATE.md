# 当前状态（2026-12-21 · **v1.1.0 模式框架升级**）

## 阶段

- **v1.1.0 · 模式框架升级**（ADR-0007）：在 v1.0.0 基础上新增占问模式（交易/抉择/事业/关系/出行/学习）+ 分模式隔离（占前告/预审/AI 提示词 profile/校验范围/免责声明/记录 `mode` 列）；`CHANGELOG.md` 已记；git tag `v1.1.0`。
- 本地 `.env`：`YIDUAN_AI_PROVIDER=aiservice`（正式解读走 API）、`YIDUAN_PRE_REVIEW=1`（本地 Bonsai 仅做预审草稿）、`YIDUAN_CASTER=项咏`。
- 未部署服务器；未改其他项目。
- 交互方式：**Telegram（纸飞机）**，复用已废弃 relationships 的交互 API 与 bot token；旧 relationships bot 未运行、未修改。

## 用占规范 v1（强制，详见 `docs/RULES.md`）

- 占前告三要素：**占问者 / 准备进行 / 占问事项**（+ 可选 **模式** 与 **现状**）；格式 `模式：交易` + 三行（或 `/占 [模式 |] 占问者 | 准备进行 | 占问事项 [| 现状]`）；默认模式交易。
- 模式：`交易 / 抉择 / 事业 / 关系 / 出行 / 学习`（`config/modes.v1.json`；别名 工作→事业/感情→关系/旅行→出行/考试→学习/通用→抉择）；未知模式拒绝（`unknown_mode`）。
- 分模式隔离：预审按模式推断/摘录；AI 提示词 base + profile（trading/general）+ 模式 guidance；输出校验通用禁词全模式、交易专属禁词仅交易；卡片免责声明按模式；记录含 `mode` 列。
- 发送后需回复 **「确认」** 才起卦（10 分钟 TTL；「取消」作废）。
- **一事一占**（占问事项最多 1 个问句）· **不诚/不疑/不义不占**（戏占/赌博/梭哈等关键词拒绝，含预审路径原始输入直接拒绝）· **初筮告**（同一事项永不再占）。
- **每日 1 卦 / 每周 3 卦 / 每月 10 卦**（北京时间）· **子时不占（23:00–01:00）**。
- 拒绝不落记录；起卦卡与 AI prompt 均以占前告/现状为准，AI 先复述，且不得据账户数字改倾向或给仓位/杠杆/止损建议。

## AI 分工（ADR-0004）

- **本地预审**：`YIDUAN_PRE_REVIEW=1` → 本机 Bonsai 2 27B（`127.0.0.1:8080`，不调网络 API）整理占前告草稿 + 规则提示；需回复「确认」才起卦。
- **正式解读**：`YIDUAN_AI_PROVIDER=aiservice` → 本机 AIService（DeepSeek `deepseek-flash`，~6–7s）；不可达回退模板卡（`--check`/`doctor` 会报失败）。
- 可选：`local`（完全离线解读，质量评估见 `docs/EVAL-local-vs-api.md`）、`auto`（API→本地回落）。
- CLI：`run.py precheck "<自然语言>"`、`run.py rules`、`run.py doctor`。

## 终审修正（ADR-0006）

1. 预审路径三不占绕过 → 原始输入命中 `banned_topics` 直接拒绝（不调用模型）。
2. `--check`/`doctor`：provider=aiservice 且 AIService 不可达 → exit 1 + 提示。
3. Telegram 处理异常兜底回复。
4. AI 输出长度/条数上限（gua_xiang 1200 / reading 4000 / 列表 20×600 / citations 10）。
5. records 同秒排序 rowid tiebreaker；预审标签回显剥离；本地解读补 temperature=0.35。

## 运行态（手动进程）

- AIService：`python3 AIService/aiserver.py --config ~/.config/bot/aiservice.json`（127.0.0.1:5010）
- YiDuan bot：`cd YiDuan && .venv/bin/python -m yiduan.main`（日志 `runtime/bot.log`）
- 本地 Bonsai：`localmodel` 管理（127.0.0.1:8080，闲置 180s 休眠，预审时自动唤醒）

## 冻结约定

- 版本 `1.1.0`，tag `v1.1.0`；`casting_rules.v1.json` / `usage_rules.v1.json` / `modes.v1.json` 冻结。
- 回归门槛：`py_compile` + `pytest -q`（**134 passed**）+ `python3 -m yiduan.main --check`（AIService 启动时 exit 0）。
- 变更需新 ADR + 升版本 + 补测试。

## 已知边界（接受）

- 同一事项按归一化文本判定，换措辞可绕过（靠自省）。
- 预审对「涨跌预测」为提示而非硬拒绝。
- 本地 27B 解读质量有波动 → 只做预审；正式解读走 API。
- 不自动读其他程序/服务器账户（现状手填/预审提取）。
- `tools/skeleton_check.py` 基线即 exit 1（既有 `sentinel`/`sentinel-um-short` 未登记，与本项目无关）。
- bot 仍沿用旧用户名 `@relationshipxy_bot`。
