# Changelog

## v1.1.0（2026-12-21 · 模式框架升级）

### 新增
- **占问模式（`config/modes.v1.json` + `yiduan/modes.py`）**：`交易 / 抉择 / 事业 / 关系 / 出行 / 学习`（默认 `交易`；支持 key / 中文 label / 别名）。
- 占前告新增可选 **`模式：…`** 行（省略默认交易）；`/占 [模式 |] 占问者 | 准备进行 | 占问事项 [| 现状]`、模板命令同格式、`--mode` CLI 参数。
- 模式驱动的隔离（减少模块间干扰）：
  - **预审 prompt**：按模式清单推断 `mode`，并按模式摘录 `intent/matter/status`（交易=持仓/盈亏/规则/信号；生活=相关处境）；草稿含模式，确认前可改；
  - **AI 提示词**：base（通用铁律）+ profile（`trading` / `general`）+ mode `prompt_guidance`；非交易不再带入「规则与退出条件/仓位/信号」措辞；
  - **输出校验**：通用禁词（结果承诺）所有模式生效；交易专属禁词（买卖指令/仓位/杠杆/止损价等）仅交易模式生效；
  - **卡片免责声明**：按模式显示（交易版 / 通用「不替代专业意见」版）；卡片显示 `模式：事业（career）`；
  - **记录**：新增 `mode` 列（旧库自动补列）；列表/回看/统计保留。
- 模板仍按原 6 个保留（交易场景）；非交易建议用 `free`（`/占`、`/卦` 或 `/卦` 模板）。

### 变更
- 占前告渲染与 `preamble` 记录以 `模式：<label>；` 开头（默认 `模式：交易；`）。
- AI prompt 升 `yiduan-interpret-v5`；`--check`/`doctor` 显示模式清单；`/规则` 显示模式列表。
- 未知模式拒绝：`unknown_mode`（列出可用模式）；预审草稿未知模式回落默认。

### 兼容
- v1.0.0 的占前告（无 `模式` 行）仍可用：默认交易；旧记录无 mode → 按交易渲染/校验。
- 3 段/4 段 `/占` 旧格式保持：4 段首段若是模式名则按「模式|占问者|准备进行|占问事项」解析，否则按旧「占问者|准备进行|占问事项|现状」。

## v1.0.0（2026-12-21 · 封存定版）

### 新增
- 高岛流略筮法（三变筮法）起卦引擎：`config/casting_rules.v1.json` 冻结 + 3 组手算固定向量；seed/left_counts 可复现。
- 用占规范 v1（`config/usage_rules.v1.json` + `yiduan/usage.py`）：占前告（占问者/准备进行/占问事项 + 可选「现状」）、一事一占、三不占关键词、初筮告（同一事项不再重占）、每日 1 / 每周 3 / 每月 10、子时不占（23:00–01:00）、确认起卦（10 分钟 TTL）。
- 自录断辞库（`data/notes.jsonl`，append-only；按 本卦动爻 → 本卦通断 → 之卦通断 匹配）。
- 本地预审/语句整理（`yiduan/precheck.py`）：本机 Bonsai 2 27B 整理占前告草稿 + 规则提示；只出草稿，需确认才起卦；原始输入命中三不占关键词直接拒绝。
- AI 解读（`yiduan/ai.py`）：`aiservice | local | auto` 提供方；正式解读默认 `aiservice`（本机 AIService → deepseek-flash）；输出 JSON 白名单 + 禁词 + 引用校验 + 长度上限 + 失败回退模板卡。
- 纸飞机（Telegram）交互：复用已废弃 relationships 的 `telegram_client.py` 与轮询/白名单/offset 模式；命令 `/占 /开仓 /持仓 /加仓 /纪律 /风险 /卦 /整理 /断辞 /规则 /列表 /看 /标记 /复盘 /模板 /帮助`。
- 记录与复盘：SQLite + JSONL 镜像（含 caster/intent/matter/status_note/preamble/规则 hash/seed/断辞命中/AI 元信息）；`review` 仅描述统计。
- CLI：`run.py cast/notes/list/show/mark/review/rules/precheck/doctor`。

### 安全 / 合规
- 只读、无下单能力、不连接交易系统；不读其他程序/服务器账户（现状由手填或本地预审提取）。
- AI 禁止具体交易指令/收益承诺/价格点位预测；引用只能来自自录断辞原文。
- 记录同秒排序 rowid tiebreaker；prefix 查询转义；旧库自动补列；Telegram token 日志脱敏；`.env` 600 且 gitignored。

### 终审修正（v1.0.0）
- 预审路径三不占绕过：原始输入命中 `banned_topics` 直接拒绝（不调用模型改写）。
- `--check` / `doctor`：`provider=aiservice` 且 AIService 不可达时自检失败（exit 1）并提示正式解读依赖。
- Telegram 处理异常兜底回复；AI 输出字段/列表/引用长度与条数上限。

### 文档
- README / docs/{RULES, CASTING, USAGE, STATE, DEVLOG, EVAL-local-vs-api, DECISIONS} / ADR-0001~0006。
