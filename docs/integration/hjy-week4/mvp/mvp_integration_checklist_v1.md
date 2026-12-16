# 第五周 MVP 三人 E2E 联调检查清单 v1（P7）

- 日期：2026-12-15
- 阶段：P7 三人 E2E 联调
- 集成分支基线：`feature/mvp-wednesday @ 8584b8a`
- 本分支：`feature/dyh-mvp-wednesday`
- 合入集成分支 merge：`98e3c7e`
- P7 后端修复提交：`ff3afd7`（提交信息 `fix: 修复E2E联调发现的P0级接口、字段与兜底逻辑问题`）
- 后续整理提交：本提交（撤回对队友前端文件的代修改动、同步更新检查清单/问题清单/回归测试）
- 第一轮全流程执行人：DyH（邓誉华）
- 覆盖链路：选择条件 → 生成 / 组卷 → 展示试卷 → 导出试卷
- 测试环境：Windows Git Bash + `venv/Scripts/python.exe`（Python 3.12）+ `OPENAI_API_KEY=""` 离线测试 + 本地 `.env` 真实 LLM 单题 + Edge 无头浏览器（本机 `http://127.0.0.1:8010/app/`）

## 1. 结论

**P7 第一轮联调完成（DyH 负责的后端范围通过）：后端 P0 / P1 已修复并回归；前端 P7-02（P0）与 P7-03（P1）已撤回代修改动并转交 CxJ，待 CxJ 修复后复验前端默认参数与失败提示，再正式进入 P8 冻结。**

- P0 问题：2 项。P7-01 组卷后端分配问题已由 DyH 修复并回归；P7-02 前端组卷页默认参数待 CxJ 修复（遵守不修改队友前端文件约束，本分支保持集成分支基线）。
- P1 问题：4 项。P7-04 IRT 约束期望已由 DyH 修复；P7-03 生成失败提示 `request_id` 待 CxJ；P7-05 生成页保留“综合应用题”选项待 CxJ；P7-06 官方蓝图旧口径为已知限制。
- P2 问题：2 项，均不阻塞演示，已记录。
- 建议：CxJ 在自身分支修复 P7-02 / P7-03 后合入集成分支，由 CxJ、HJY 在各自本机对本次改动与各自负责模块复签一次，随后按 P8 流程产出 `mvp_freeze_note_v1.md`。

## 2. 测试分工与结果

> 第一轮全流程由 DyH 在本机执行；下表按模块归属列出测试内容、执行结果与复签建议。浏览器复验使用集成基线前端文件（未包含 DyH 的任何前端代码改动），组卷按页面手工选择的合法自定义参数执行。

| 成员 | 负责模块 | 本次测试内容 | 测试方式 | 结果 | 确认状态 |
|---|---|---|---|---|---|
| DyH | 生成接口、三级兜底、trace、失败样例、组卷、导出后端行为 | 无 Key 默认生成（LLM 失败 → 缓存）、无可用结果失败响应、真实 LLM 单题生成、组卷默认/冲突与比例分配、JSON / DOCX 导出、P5/P6/P7 契约测试 | 无头 Edge + `TestClient` + 临时 `uvicorn` + 离线 pytest + 本地真实 Key 单题自检 | 通过（P7-01、P7-04 已修复并回归） | 已确认 |
| HJY | 数据口径、契约、60 核心题、15 缓存题、116 占位题过滤、审计 | 基线 52 / 52、`audit_passed=True`、冻结 JSONL SHA256 未变化、题库 300 / 184 / 116 口径与契约 | 仓库基线脚本 + 审计脚本 + 离线测试 + 接口实测 | 通过 | 第一轮由 DyH 脚本复核；建议 HJY 本机复签 |
| CxJ | 页面交互、来源展示、空数据、失败提示、组卷冲突展示、导出按钮 | 页面加载与筛选列表、默认生成来源标签、失败空结果提示、合法自定义参数组卷完成态、冲突态约束报告、JSON 下载按钮、metrics / 生成题库 / 盲评页面切换 | Edge 无头浏览器真实页面操作 + JS 语法检查 + P6 契约测试 | 页面基线交互与合法参数链路通过；页面默认参数 P7-02 与失败提示 `request_id` P7-03 仍待 CxJ 修复 | 待 CxJ 修复 P7-02 / P7-03 后复签 |

## 3. 8 项必查项核对

| # | 必查项 | 期望 | 实测证据 | 结果 |
|---|---|---|---|---|
| 1 | 字段一致 | 生成 `POST /api/generation/request`、`data.source=llm/cache/frozen/null`、`items[*].options` 为数组；组卷 `POST /api/paper/compose-preview` 保留 `constraint_report` / IRT / 请求实际题量总分；导出 `GET /api/papers/{paper_id}/export`；`POST /api/papers/export` 仅预留 | 浏览器默认生成 `source=cache`、options 均按数组渲染；组卷在页面手工选择合法参数（10 题 / 20 分 / 单选题 1.00 / 综合题 0.00）后返回 7 项约束报告、请求/实际 10 / 10、20 / 20、3 个真实导出按钮；冲突态仍保留 7 项约束报告与导出按钮；`POST /api/papers/export` 返回 `status=reserved` 且前端不调用；P6 + P7 契约测试通过 | 通过（前端默认参数 P7-02 待 CxJ） |
| 2 | 数量正确 | 生成返回请求数量、组卷实际题量与导出题量一致 | 默认生成 5 题，`selected_count=5`；合法自定义参数组卷 10 题，`question_count_actual=10`；导出 JSON `questions=10`、`answers=10`；DOCX 可打开（10 题卷含参考答案与解析） | 通过 |
| 3 | 答案合法 | 生成题答案为选项标签且合法；导出答案与题号一一对应 | 默认缓存 5 题答案均在选项 A–D 标签内；真实 LLM 单题答案 `A`；导出 JSON 10 份 `answers[*].answer ∈ {A,B,C,D}`，`questions` 不泄露答案；DOCX 含“参考答案与解析” | 通过 |
| 4 | 解析非空 | 生成题 `explanation_text` 非空；导出 `include_answers=true` 时解析非空 | 默认生成 5 题 `explanation_text` 全部非空；真实 LLM 单题解析非空；导出 JSON `answers[*].explanation` 10 / 10 非空；DOCX 可读出参考答案与解析 | 通过 |
| 5 | 占位题不出现 | 生成、组卷、导出、页面展示全链路过滤 `is_placeholder=true` | 浏览器生成结果占位题徽标 0 个；接口 `items` 与组卷 `selected_items` 无占位题；导出过滤占位题；基线 300 / 184 / 116 口径 52 / 52 PASS、审计 `audit_passed=True` | 通过 |
| 6 | LLM 失败可回退 | 无 Key / LLM 失败时自动降级到缓存题或冻结题库并展示来源与降级说明；全部层级无结果时返回标准失败信息 | 无 Key 默认生成：前端显示来源“LLM 缓存题”、5 题、无占位、note 为“LLM 实时生成不可用，已降级为预生成缓存题。”；P5 测试覆盖 LLM 失败→缓存/冻结；无可用约束时 `success=false`、`data.status=failed`、`data.source=null`、`data.note` 与 `msg` 含 `request_id`，页面显示中文失败提示；页面同时展示 `request_id` 需 CxJ 修复 P7-03 | 通过（页面 `request_id` 展示待 CxJ P7-03） |
| 7 | 导出文件可打开 | `GET /api/papers/{paper_id}/export?format=json` / `format=docx` 返回真实可打开文件 | JSON：HTTP 200、`application/json`，可解析，10 题 / 10 答案；浏览器点击“下载 JSON”实际保存 `408 个性化模考卷.json` 并可解析；DOCX：HTTP 200、OOXML 类型，`ZipFile.testzip() is None`、含 `word/document.xml` 与“参考答案与解析”；学生卷 JSON 不含答案与解析 | 通过 |
| 8 | 页面不崩溃 | 默认生成、失败空结果、合法参数组卷、故意冲突、页面切换、导出按钮均不白屏、不抛 JS 异常 | Edge 无头浏览器（集成基线前端）：页面加载 20 条题目卡片；默认生成 5 道；失败显示“无结果”与中文提示（页面暂未显示 `request_id`，P7-03）；手工选择合法参数后组卷显示“完成”与 10 题；故意设置 30 分冲突显示“有冲突”且保留 7 项约束报告与导出按钮；metrics / 生成题库 / 盲评页面切换均无 error-box；无 JS 异常，仅 1 条 `favicon.ico` 404（P2）；页面默认参数仍为 47 题 / 150 分 / 0.85 / 0.15（P7-02） | 通过（默认参数 P7-02、失败 `request_id` P7-03 待 CxJ） |

## 4. 问题清单汇总

完整记录见 `cxj-frontend/docs/week4_integration_issue_list.md` 的“P7 三人 E2E 联调问题清单（2026-12-15）”章节。

| 编号 | 严重级别 | 摘要 | 负责人 | 状态 |
|---|---|---|---|---|
| P7-01 | P0 | 组卷接口题型比例按英文原始值比较中文键，导致四科比例/个性化权重失效、实际题型英文 | DyH | 已修复 |
| P7-02 | P0 | 前端组卷页默认 47 题 / 150 分 / 综合题 0.15 与 MVP 184 单选题池冲突，默认提交直接硬约束失败 | CxJ | 待修复（DyH 已撤回代修，未修改队友前端文件） |
| P7-03 | P1 | 生成失败提示只取 `data.note`，页面未显示 `msg` 中的 `request_id` | CxJ | 待修复（DyH 已撤回代修，未修改队友前端文件） |
| P7-04 | P1 | `IRT难度分布` 约束报告期望固定为默认难度分布，未跟随请求 `difficulty_distribution` | DyH | 已修复 |
| P7-05 | P1 | 生成页保留“综合应用题”选项，MVP 生成仅支持单选题 | CxJ | 待修复（非阻塞） |
| P7-06 | P1 | 官方蓝图来自旧 846 题库，题量/总分与 MVP 184 单选题池不匹配 | CxJ / DyH | 已知限制（P8 后用自定义参数演示） |
| P7-07 | P2 | `GET /favicon.ico` 404 | CxJ | 待处理（可忽略） |
| P7-08 | P2 | 默认组卷 `IRT难度分布` 因可用池难度偏 medium 显示未满足（不影响 `success=true` 与导出） | HJY / DyH | 已知数据分布限制 |

## 5. 本次 P7 修复与交付文件

| 文件 | 变更 |
|---|---|
| `app/question_bank.py` | 修复 `compose` 的题型比例/四科比例/个性化权重归一分配与 `actual_type_distribution` 中文口径；修复 `score_per_type` 分值查找与 `allocate_counts` 余数分配 |
| `app/main.py` | `apply_irt_calibration_to_result` 接收请求难度分布作为约束报告 expected |
| `cxj-frontend/web/index.html` | 已撤回 P7 代修改动，恢复为集成分支基线（未修改队友前端文件） |
| `cxj-frontend/web/app.js` | 已撤回 P7 代修改动，恢复为集成分支基线（未修改队友前端文件） |
| `tests/test_week2_api.py` | 新增组卷比例/题型/难度期望回归测试 |
| `tests/test_p7_e2e_contract.py` | 后端组卷比例分配与中文题型/分值回归测试（不包含对队友前端文件的断言） |
| `cxj-frontend/docs/week4_integration_issue_list.md` | 记录 P7-01 ~ P7-08 问题清单 |
| `docs/integration/hjy-week4/mvp/mvp_integration_checklist_v1.md` | 本 P7 联调检查清单 |
| `docs/integration/hjy-week4/mvp/README.md` | 更新后的 MVP 文档索引 |

## 6. 自检与复现证据

```text
OPENAI_API_KEY="" venv/Scripts/python.exe -m pytest tests -q
195 passed, 1 warning in 59.76s

venv/Scripts/python.exe scripts/check_mvp_baseline.py
checks : 52
pass   : 52
warn   : 0
fail   : 0
总判定 : PASS

venv/Scripts/python.exe utils/hjy-week4/audit_baseline.py
audit_passed=True

node --check cxj-frontend/web/app.js
JS_SYNTAX_OK
```

无头浏览器复验（集成基线前端，未修改队友前端；组卷手工选择合法参数）：

```text
PAGE_LOAD {"composeScore":"150","composeCount":"47","typeSingle":"0.85","typeComp":"0.15"}
GEN_DEFAULT {"state":"5 道","source":"LLM 缓存题","rows":5,"placeholderBadges":0}
GEN_FAIL {"state":"无结果","error":"生成失败：当前约束下没有可用题目，请放宽学科、知识点、难度或年份条件。"}  # P7-03 待 CxJ
COMPOSE_FILL_VALID {"score":"20","count":"10","single":"1.00","comp":"0.00"}
COMPOSE_DEFAULT {"state":"完成","selected":10,"exportButtons":3,"题量/总分/四科分布/题型分布/知识点覆盖/难度分布":"通过","IRT难度分布":"未满足(P7-08)"}
EXPORT_FETCH {"jsonStatus":200,"jsonType":"application/json","questions":10,"answers":10,"explanationsNonEmpty":true,"docxStatus":200,"docxBytes":7636}
EXPORT_DOWNLOAD {"files":["408 个性化模考卷.json"],"parsed":{"questions":10,"answers":10}}
COMPOSE_CONFLICT {"state":"有冲突","selected":10,"exportButtons":3}
JS_ERRORS ["LOG_ERROR: .../favicon.ico 404"]
```

冻结文件哈希复核（合并集成分支并完成 P7 修复后仍一致）：

```text
mvp_question_subset_v1.jsonl                 a5768efc...a46dd1  一致
demo_llm_generation_cache_v1.jsonl           cef03a7b...b88ec   一致
demo_llm_generation_trace_v1.jsonl           ce514274...25a6    一致
```

真实 LLM 单题自检（使用本地 `.env` 配置，密钥未输出、未提交）：

```text
elapsed=16.07s success=True source=llm count=1
question_type=单选题 options=4 answer=A explanation_nonempty=True placeholder=False validation_status=passed
note=LLM 实时生成成功。
```

## 7. 是否可进入 P8 冻结

**结论：DyH 负责的后端/数据范围已具备进入 P8 条件；但前端 P0 问题 P7-02 与 P1 问题 P7-03 仍待 CxJ 修复，建议修复合入集成分支并复验后再正式进入 P8 冻结。**

1. DyH 已修复后端 P7-01、P7-04，并通过完整离线回归与无头浏览器合法参数链路复验；全量测试 `195 passed`、基线 `52 / 52 PASS`、审计 `audit_passed=True`。
2. 数据、契约与冻结哈希未变化；DyH 未修改队友分支或队友前端文件，`cxj-frontend/web/index.html`、`app.js` 已撤回本次代修并恢复为集成分支基线。
3. 前端 P7-02（组卷页默认参数 P0）与 P7-03（生成失败提示 `request_id` P1）已记录 `week4_integration_issue_list.md`，需 CxJ 在自身分支修复后复验；P7-05 / P7-06 建议在 P8 后按迭代排期处理。
4. CxJ 修复 P7-02 / P7-03 后，建议 CxJ、HJY 在各自本机对各自负责模块做最终复签，随后按 P8 流程产出 `mvp_freeze_note_v1.md`。
