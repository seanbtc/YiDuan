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

## 2026-12-21 · 本地模型预审 + 离线解读（ADR-0003）

**完成内容**
- `yiduan/ai.py`：新增 provider `aiservice | local | auto`（`YIDUAN_AI_PROVIDER` / `config/ai.json`）；`local` 直连本机 Bonsai llama-server（`/v1/chat/completions`，`reasoning_effort=none`，自动 `localmodel up bonsai`，JSON 去围栏/尾逗号解析，仍走白名单/禁词/引用校验）；`_extract_json`；prompt 升 `yiduan-interpret-v3`（显式上/下卦并要求照抄）。
- 新增 `yiduan/precheck.py`：确定性软预审 `lint_text`（涨跌预测/引导性/多问句/禁问词）+ 本地模型整理占前告草稿（只产草稿，不自动起卦）。
- `flows.py`：纯文本问题（`YIDUAN_PRE_REVIEW=1`）→ 本地预审草稿 → 回复「确认」起卦；新增 `/整理 <自然语言>`；`/开仓 等模板命令 + 自然语言` 也走预审；模型不可用/不完整回退格式指引；草稿仍过 `usage.check_allowed`。
- `run.py`：新增 `precheck "<text>"`；`doctor` 显示 provider/AIService/LocalModel；`main.py --check` 同步；`config.py` 新增 `ai_provider`/`pre_review_enabled`；`.env` 设 `YIDUAN_AI_PROVIDER=local`、`YIDUAN_PRE_REVIEW=1`（`.env.example` 同步）。
- 文档：新增 `ADR-0003`；更新 README/USAGE/RULES/STATE/DECISIONS。

**验证**
- `python3 -m py_compile run.py yiduan/*.py tests/*.py` → OK；`.venv/bin/python -m pytest -q` → **103 passed**（+20：ai local/provider/extract_json、precheck、flows 草稿流、cli precheck/doctor）。
- 真实本地预审（无 AIService）：`run.py precheck "…连涨两天…能涨到 12 万吗？"` → 10.2s，草稿 ok、issues 含规则+模型预审。
- 真实本地解读（先停 AIService）：临时 base + `YIDUAN_AI_PROVIDER=local` 跑 `cast`（open_timing，seed 42）→ 44.4s，`ai_status=ok`、`ai_model=bonsai-2-27b`、`tendency=不利`、usage/latency/prompt_hash 落库、合规校验通过。
- 重启 bot 并 `--check`（provider=local；AIService 停止，LocalModel 运行中）。

**质量评估（本地 vs API，见 `docs/EVAL-local-vs-api.md`）**
- 本地 n=9 / API n=4：本地 9/9 通过 JSON+合规校验、0 卦象组成错误、9/9 复述占前告、4/4 正确引用断辞；明显小错 2/9（叠词「腐腐」、六四爻位描述错）、轻微术语不精确 2/9（九爻/九五）、同题重跑倾向不同 1/2 组；中位时延 63.0s vs API 6.4s，中位长度 202 vs 365。
- API 4/4 无错、更详细、~6.4s。
- 结论：本地可作离线参考（确定性卦象/断辞/规则以程序为准），日常更稳建议 `auto` 或 `aiservice`；本地适合预审草稿（~10s）。
- 评估时给本地请求补上 `temperature=0.35`（此前缺省），AIService 已停（provider=local）。

## 2026-12-21 晚 · 分工定案（ADR-0004）：本地预审 + API 正式解读

- `.env`：`YIDUAN_AI_PROVIDER=aiservice`、`YIDUAN_PRE_REVIEW=1`（`.env.example` 同步默认 aiservice）；本地解读保留为可选。
- 预审（`precheck.py`）只调本地 Bonsai，不依赖 AIService；新增去标签回显（「准备进行：…」→「…」）。
- `--check`/`doctor`：provider=aiservice 且预审开启时同时显示 AIService 与 LocalModel(Bonsai) 状态。
- 文档：新增 `ADR-0004`；更新 README/USAGE/RULES/STATE/DECISIONS。
- 验证：`pytest -q` → **104 passed**；真实链路 `run.py precheck` → 本地 `bonsai-2-27b`（~11.2s，无网络 API）；`run.py cast` → `deepseek-flash`（~7.6s，`ai_status=ok`、`tendency=宜守`）；AIService 已启动（PID 15398）、bot 已重启（PID 15405），`--check` 全绿。

## 2026-12-21 · 占前告可选「现状」字段（方案 A，ADR-0005）

- `config/usage_rules.v1.json`：`preamble.labels.status=现状`、`status_format`、`status` 0–120 字；`usage.py` 解析/校验/格式化支持可选 `status`；`/占`/模板命令支持 `占问者 | 准备进行 | 占问事项 [| 现状]`。
- `engine.py` 记录新增 `status_note`（旧库补列）；`card.py` 卡片单独展示 `现状：…`；`ai.py` prompt 升 `yiduan-interpret-v4`（user 加 `【现状】`；system 要求复述现状，且明确「现状只作背景、不得据数字改倾向或给仓位/杠杆/止损建议」）；`precheck.py` 本地预审单独摘录 `status`（不混入 intent/matter），CLI `precheck` 打印现状；`run.py cast --status`。
- 修复：records `list/all/get-prefix/repeated` 同秒排序加 `rowid` tiebreaker。
- 文档：新增 `ADR-0005`；更新 RULES/USAGE/README/STATE/DECISIONS。
- 验证：`pytest -q` → **111 passed**；真实本地预审（带现状口语）→ 草稿含 `现状：持有BTC多单，浮盈中，未破规则，连涨两天，系统给多单信号`；真实 API `cast --status` → 卡片含现状、`deepseek-flash` 开头复述占前告+现状、倾向宜守、未给交易参数（14.0s）。

## 2026-12-21 · 终审 + v1.0.0 封存定版（ADR-0006）

- 终审发现并修复：① 预审可绕过三不占（原始输入含禁问词被模型改写为干净草稿）→ `pre_review` 先检原始文本命中 `banned_topics` 直接 `refused`（不调用模型），flows/CLI 显示「【不予起卦】」；② `--check`/`doctor` 在 provider=aiservice 且 AIService 不可达时改为 exit 1 + 提示；③ Telegram 处理异常兜底回复「处理失败…」；④ AI 输出上限（gua_xiang 1200 / reading 4000 / 列表 20×600 / citations 10，超限 rejected 回退）；⑤ 其余小项：records 同秒 rowid 排序、预审标签回显、本地 temperature。
- 版本 `0.1.0 → 1.0.0`；新增 `CHANGELOG.md`、`ADR-0006`；更新 README/STATE/DECISIONS。
- 验证：`py_compile` OK；`.venv/bin/python -m pytest -q` → **117 passed**；`python3 run.py precheck "我想梭哈一把，现在追多合适吗？"` → 直接拒绝（不调用模型）；`--check` → provider=aiservice / AIService OK / LocalModel 运行中 / 预审开（exit 0）；API 真实解读仍正常。
- 封存：提交并打 tag `v1.0.0` 推送 GitHub（`seanbtc/YiDuan`）。


## 2026-12-21 · v1.1.0 模式框架（ADR-0007）

- 新增 `config/modes.v1.json` + `yiduan/modes.py`：`交易/抉择/事业/关系/出行/学习`（默认交易；别名解析；`UnknownMode`）；字段 label/aliases/desc/profile/disclaimer/prompt_guidance/examples；校验 label/profile/别名唯一。
- 占前告：`preamble.labels.mode=模式`、可选；`format_preamble` 前缀 `模式：<label>；`；标签别名 模式/占问模式/类别/类型；`/占 [模式 |] 占问者 | 准备进行 | 占问事项 [| 现状]`（3/4/5 段兼容，`模式：X | …` 前缀）；未知模式拒绝 `unknown_mode`。
- 预审 `precheck.py`：prompt 加入模式清单与推断规则；输出 `mode` 并归一化（未知/空→默认）；草稿显示模式；intent/matter/status 按模式语义。
- AI `ai.py`：拆 `SYSTEM_PROMPT_BASE` + `PROFILE_PROMPTS[trading|general]` + 模式 `prompt_guidance`；user 加 `【模式】label（key）`；`validate_output` 按 profile 选禁词（通用禁词全模式；交易专属仅 trading）；prompt 升 `yiduan-interpret-v5`。
- 卡片：显示 `模式：<label>（<key>）`，免责声明按模式；记录加 `mode` 列（旧库补列）；`engine.cast_session(mode=)`；`run.py cast --mode`、`precheck` 显示模式；`doctor`/`--check`/`/规则` 显示模式清单。
- 文档：`ADR-0007`、`CHANGELOG v1.1.0`、README（手册）v1.1.0、RULES/USAGE/STATE/DECISIONS 同步；桌面手册生成 v1.1.0 副本。
- 测试：新增 `tests/test_modes.py` 6 项 + usage/precheck/ai/engine/card/flows/cli/main 模式用例 → **134 passed**。
- 验证：真实本地预审非交易口语（→ 模式：事业 草稿）；真实 API `--mode 事业` 解读（通用免责声明/复述模式）；默认交易回归；`--check` 显示 6 模式；重启 bot。
