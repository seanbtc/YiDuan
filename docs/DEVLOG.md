# 开发日志

## 2026-12-20 · T0–T7（v0.1.0）

**完成内容**
- T0：新建独立仓库 `YiDuan/`（独立 git，未提交/未推送）；文档骨架 + ADR-0001；未改其他项目（未动 Web/system_map/README/start_all）。
- T1：冻结起卦规格 `config/casting_rules.v1.json`（略筮法三变：上卦÷8 → 下卦÷8 → 变爻÷6；余 0 取 8/6）+ 3 组手算固定向量；`docs/CASTING.md`；问题模板 `config/questions.json`（6 个）；AI 配置 `config/ai.json`。
- T2：`yiduan/hexagram.py`（64 卦全表 + 爻题 + 变卦）、`yiduan/casting.py`（seed 可复现、left_counts 向量）。
- T3：`yiduan/notes.py`（自录断辞 append-only JSONL，匹配优先级：本卦动爻 → 本卦通断 → 之卦通断）。
- T4：`yiduan/record.py`（SQLite + JSONL 镜像；prefix 查询；24h 重占标记；mark；kv offset）。
- T5：`yiduan/ai.py`（AIService 客户端 + 提示词 v1 + JSON 白名单/禁词/引用校验 + 降级）、`yiduan/card.py`（六爻图 + 决策参考卡）、`yiduan/engine.py`（CLI/Telegram 共用会话）。
- T6：`yiduan/review.py`（仅描述统计）。
- T7：`yiduan/telegram_client.py`（复用 relationships 交互 API，token 脱敏）、`yiduan/flows.py`（自然语言=占问 + 斜杠命令）、`yiduan/main.py`（poller/worker/白名单/offset + `--check`）、`run.py` CLI、`doctor`。
- 配置：`YiDuan/.env`（600，gitignored）从已废弃的 relationships `.env` 复用 bot token 与白名单；未改 relationships 仓库/数据。
- 本地 venv：`uv venv .venv` + pytest/requests。

**验证**
- `python3 -m py_compile run.py yiduan/*.py tests/*.py` → OK。
- `.venv/bin/python -m pytest -q` → **61 passed**。
- 真实链路：手动起本机 AIService（127.0.0.1:5010，`~/.config/bot/aiservice.json`），临时 base 目录跑 `run.py cast`（`open_timing`、`discipline`、自录断辞命中 乾为天九五→火天大有）→ `ai_status=ok`、`ai_model=deepseek-flash`、usage/latency 落库；AI 正确引用自录断辞（citations）；`review/list/show` 正常。
- `python3 -m yiduan.main --check` → Telegram OK `@relationshipxy_bot`、规则 v1、模板 6、白名单 1；bot 已手动启动（poller 运行）。
- `python3 tools/skeleton_check.py` → 基线即 exit 1（既有 `sentinel` / `sentinel-um-short` 未登记，非本批引入；本批未改 Web/骨架）。

**自查修正**
- `run.py show` 前缀不唯一时原先抛 traceback → 已捕获并返回 exit 2；补测试。
- record prefix LIKE 查询加 `ESCAPE` 防通配符误匹配。
- AI 禁词规则去掉易误杀的「应该/可以开仓」类元讨论；保留指令式表达拦截，并加「不要/不宜 + 动作」拦截。
- 清理 flows 未使用 import。

**遗留/下一步**
- 未提交/未推送（待用户明确指令）。
- AIService 与 bot 当前为手动启动的后台进程（见 STATE）；本机重启后需手动再起。
- 两周试用后再评估是否接入系统状态 / 钉钉 / Web 页 / 《高岛易断》语料（需授权）。

## 2026-12-20 晚 · 用占规范 v1（ADR-0002）

**完成内容**
- 新增 `config/usage_rules.v1.json` + `yiduan/usage.py`：占前告三要素（占问者/准备进行/占问事项）、一事一占（问句≤1）、三不占关键词、初筮告（同一事项永不再占）、每日 1 / 每周 3 / 每月 10（BJT）、子时不占（23:00–01:00）、确认 TTL 10 分钟。
- `engine.cast_session` 统一校验（CLI/Telegram 共用）；记录新增 `caster/intent/matter/preamble/usage_rules_version/usage_rules_sha256`，旧库自动补列；拒绝不落记录。
- `flows.py` 改为两步流程：占前告（多行标签 / `/占` / 模板命令 + `|`）→ 待确认 → 「确认」起卦 / 「取消」；新增 `/规则`；纯文本无占前告只回格式指引。
- `ai.py` prompt 升 `yiduan-interpret-v2`：占前告为唯一语境，要求先复述占前告、不得扩展/更改事项、不得预测具体价格/点位/时间。
- `run.py`：`cast` 必填 `--intent`、`--caster` 默认取 `YIDUAN_CASTER`；新增 `rules`；`doctor` 显示用占规范；`main.py --check` 显示用占规范与占者名。
- 文档：新增 `docs/RULES.md`、`docs/DECISIONS/ADR-0002.md`；更新 README/USAGE/STATE/DECISIONS。
- `.env` 增加 `YIDUAN_CASTER=项咏`（未打印/未入库）。

**验证**
- `python3 -m py_compile run.py yiduan/*.py tests/*.py` → OK。
- `.venv/bin/python -m pytest -q` → **83 passed**（新增 test_usage 12 项 + flows/cli/engine/ai/card/record 更新）。
- 真实链路（临时 base）：严格配置在 23:17 CST 被「子时不占」拒绝；临时关闭子时后：起卦成功（占前告卡片）→ 同事项被「初筮告」拒绝 → 同日新事项被「每日上限」拒绝 → 「梭哈」被「不义不占」拒绝 → 两个问句被「一事一占」拒绝。
- 真实 AI（临时 base，占前告 `open_timing`）：`ai_status=ok`、AI 开头复述占前告、倾向宜守、记录含占前告与规则 hash。
- 重启 Telegram bot（新 PID 见收尾汇报）；`--check` 通过。

**自查修正**
- `_cmd_pipe_cast` 缺 chat_id 参数（测试发现）→ 已修。
- CLI `--intent` 由 argparse 强制（缺参 exit 2）；caster 缺失走 CastRefused（exit 3）。
- `usage.now_bjt()` 便于测试固定时间，避免真实时钟落入子时导致测试波动。
