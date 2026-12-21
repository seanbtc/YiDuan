# Changelog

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
