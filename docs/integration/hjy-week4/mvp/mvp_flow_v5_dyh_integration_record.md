# MVP 主链路 v5 DyH 后端接口联调与整改记录

- 日期：2026-12-16
- 分支：`feature/dyh-mvp-wednesday`
- 依据：`mvp_flow_integration_handoff_v5.md`
- 范围：DyH 负责的后端主链路断点与接口（未修改 CxJ 前端及 HJY 数据文件）

## 1. 整改项对应关系

| 问题编号 | 整改内容 | 实现位置 |
|---|---|---|
| P-01 | 上传样例卷后支持真实 PDF / DOCX 文本提取与分析 | `app/exam_analysis.py`、`POST /api/exams/{upload_id}/analyze` |
| P-02 | `ParseAgent` 不再返回固定模拟蓝图，按文本题号、选项、难度标记与知识点词表分析 | `agent/parse_agent.py` |
| P-03 | 新增稳定 `analysis_id` 与持久化分析结果，刷新后可查询 | `exam_analyses` 表、`GET /api/exams/{upload_id}/analysis` |
| P-06 | 新增当前生成批次审核接口，支持 approve / reject、拒绝原因、重复审核最新为准 | `POST /api/generation/{job_id}/review` |
| P-07 | 个性化组卷支持 `generation_job_id`，仅读取当前批次 approved 且非占位题 | `POST /api/papers/personalized-preview` |
| P-08 | 预览与导出使用同一份题目快照（`export_items`），导出顺序与预览一致 | `compose_preview` / `personalized_preview` 持久化快照 |

## 2. 新增 / 扩展接口

### 2.1 样卷分析

- `POST /api/exams/upload`：保留原上传接口，返回 `upload_id`（兼容原 `parse_reserved` 状态字段）。
- `POST /api/exams/{upload_id}/analyze`
  - 支持请求体 `{"force": false|true}`（也兼容 `?force=true`）：默认复用同一 `upload_id` 已完成的
    分析结果，`force=true` 才重新提取文本分析并生成新的 `analysis_id`。
  - 根据 `upload_id` 读取已上传 PDF / DOCX，提取文本后交给 `ParseAgent.analyze_text`。
  - 返回并持久化：`upload_id`、`analysis_id`、`status=completed`、`question_count`、
    `question_type_distribution`、`knowledge_point_distribution`、`difficulty_distribution`、
    `style_summary`、`kp_candidates`。
  - `kp_candidates` 仅输出锁定知识点词表中的 `kp_id` / `kp_name`。
  - 文件损坏、无有效文本或解析异常返回明确中文错误（`success=false`，不返回 500）。
- `GET /api/exams/{upload_id}/analysis`
  - 从 SQLite 读取该上传记录最新分析结果，刷新页面后 `analysis_id` 与分布保持一致。

### 2.2 生成接口追溯字段

- `POST /api/generation/request` 的 `GenerationConstraints` 新增可选 `upload_id`、`analysis_id`。
- 生成结果顶层回传 `upload_id`、`analysis_id`，并随 `request` 一起落库到 `generation_jobs`。
- 生成批次初始题目 `review_status=pending_review`、`review_decision=null`；`validation_status=passed`
  仍只表示自动校验通过。
- 兼容前端联调别名 `selected_kp_ids`（未传 `knowledge_points` 时自动映射为薄弱知识点）。

### 2.3 当前批次审核

- `POST /api/generation/{job_id}/review`
  - 请求字段：`question_id`、`decision`（仅 `approve` / `reject`）、`reason_code`、`comment`、`reviewer`。
  - 校验题目必须属于当前 `job_id`，占位题不可审核；`reject` 必须提供 `reason_code` 或 `comment`。
  - 审核记录写入独立表 `generation_review_records`，同一题多次审核按最新一条生效。
  - 响应返回审核记录、`review_status`（`approved` / `rejected`）与当前批次审核汇总。
- `GET /api/generation/{job_id}`
  - 返回结果叠加当前批次审核状态：每题 `review_status` 为 `approved` / `rejected` / `pending_review`，
    `review_decision` 为 `approve` / `reject` / `null`，并返回 `review_summary` 数量统计。

### 2.4 个性化组卷

- `POST /api/papers/personalized-preview` 新增可选 `generation_job_id`。
  - 传入 `generation_job_id` 时：只读取该批次题，只选择当前批次 `review_status=approved` 的题，
    强制过滤 `is_placeholder=true`，忽略调用方 `only_approved=false`；结果持久化并返回 `paper_id`、
    `generation_job_id`、`upload_id`、`analysis_id`。
  - 不传 `generation_job_id` 时保持原有行为。
- 组卷结果保存预览题目快照 `export_items`；`GET /api/papers/{paper_id}/export` 直接读取该快照，
  保证 JSON / DOCX 导出题目顺序、题量与预览一致。

## 3. 验证记录

离线全量回归：

```text
OPENAI_API_KEY="" venv/Scripts/python.exe -m pytest tests -q
220 passed, 1 warning in 28.90s
```

v5 全链路冒烟（离线无 Key，DOCX 样例卷）：

```text
上传样卷 → upload_id
POST analyze → analysis_id，question_count=10，single_choice=10
GET analysis → analysis_id 一致，kp_candidates 命中锁定知识点库
POST /api/generation/request（带 upload_id / analysis_id）→ job_id，10 道单选，review_status=pending
审核：6 approve + 4 reject → GET job review_summary approved=6 / rejected=4 / pending=0
POST /api/papers/personalized-preview（generation_job_id）→ paper_id，仅 6 道 approved，无 rejected / 占位题
GET /api/papers/{paper_id}/export?format=json → 6 题、6 答案，顺序与预览 selected_items 一致
GET export?format=docx → HTTP 200，可打开
```

补充验证：

- 损坏 DOCX 分析返回 `success=false` 与中文错误，无 500。
- 非当前批次题目审核、无理由拒绝、非法 decision 均返回失败且不改变审核状态。
- 重复审核（approve → reject）以最新一次为准，rejected 题不会进入组卷。
- cache 来源生成批次（10 题）审核 2 道 approved 后组卷导出正常，验证非冻结题 ID 也能完成闭环。
- 对照 `mvp_flow_integration_handoff_v5.md`，本次未改动 `cxj-frontend/` 前端文件与 HJY 冻结数据。

## 4. 成品流程 Agent 与旧前端接口对齐补充（2026-12-16）

依据 `mvp_flow_connection_diagram_v1.md` 与本地队友分支快照（未修改任何队友文件）：

- **真实出题 Agent 恢复**：`agent/question_agent.py` 接入真实 LLM（并发受控、轨迹落盘、
  结构化校验）并调用 `ValidateAgent`；`core/knowledge_boundary.py` 与验证 Agent 的
  相邻知识点边界规则同步恢复；`/api/question/generate` 不再是模拟题。
- **主生成接口接入 Agent**：`POST /api/generation/request` 第一级 LLM 实时生成改为通过
  `QuestionAgent.generate_single` → `ValidateAgent`，只接受自动校验通过的题目，
  仍保留原三级兜底（LLM 实时 → 15 道缓存 → 184 可用冻结题库）与 `source` / trace 契约。
- **旧前端审核链路接通当前生成批次**：兼容最新 CxJ 前端快照仍调用的
  `GET /api/reviews/pending`、`GET /api/questions/{id}`、`POST /api/questions/{id}/review`、
  `GET /api/questions/{id}/review-history`；生成批次题目可查看详情、审核并持久化到
  `generation_review_records`（旧前端 `return` 映射为批次 `reject`），不再落到冻结题库。
- **组卷/calibration 兼容**：生成批次题目可进入 IRT 校准；`_generation_item_to_record`
  补齐误解标签字段；`POST /api/papers/personalized-preview` 传 `generation_job_id` 时仍严格
  只使用当前批次 approved 且非占位题，并输出“只使用 approved 题”约束检查；导出继续读取同一
  预览快照，JSON 导出过滤 `source_type` / `generation_status` / `validation_status` /
  `is_placeholder` / `generation_trace` 等内部字段。
- **接口覆盖对照**：根后端包含所有队友快照的既有路由，并新增 v5 的
  `/api/exams/{upload_id}/analyze`、`/api/exams/{upload_id}/analysis`、
  `/api/generation/{job_id}/review`。

离线全量回归（最终）：

```text
OPENAI_API_KEY="" venv/Scripts/python.exe -m pytest tests -q
220 passed, 1 warning in 28.90s
```

冻结数据 SHA256 保持不变：

```text
demo_llm_generation_cache_v1.jsonl  cef03a7bd04425a07bd36723895d6fa8b06dc1c01fdcfbef93796e57122b88ec
demo_llm_generation_trace_v1.jsonl  ce514274678d877bfc99e8445ac1564bb61772aec0ae6d20be30843aa54625a6
mvp_question_subset_v1.jsonl        a5768efcdddd4e40c4256b13d774ab678c9ca2ce752c1b7ab2358e7950a46dd1
```

## 4.1 v5 Mock 数据契约测试

- 使用 `tests/fixtures/mvp_flow_v5/`（或交接包 `mvp_flow_v5/tests/fixtures/mvp_flow_v5/`）中的
  `upload_success`、`sample_analysis_success`、`generation_request_success/failed`、
  `generation_batch_questions`、`review_decisions`、`personalized_preview_success` 驱动接口契约测试。
- 覆盖 fixture 自检、上传响应字段、分析响应字段、生成 10 题字段、6 approved / 4 rejected 审核回放、
  当前批次 approved-only 组卷、预览与导出一致及失败响应字段。
- 上传接口响应 `msg` 对齐 fixture 为 `ok`，`data.message` 为 `文件已保存`。

## 4.2 最终全面审计与对齐补充（2026-12-16）

对照 `mvp_flow_connection_diagram_v1.md`、`mvp_flow_integration_handoff_v5.md` 与
`mvp_flow_v5/` 全量文件完成逐项审计后，补充以下对齐：

- **题型口径统一**：当前生成批次 `POST /api/generation/request`、`GET /api/generation/{job_id}`、
  当前批次 `POST /api/papers/personalized-preview` 的 `selected_items`、JSON 导出题目统一输出
  `question_type=single_choice`（对齐 D-02 与 `generation_batch_questions.json`）；旧冻结题库查询
  接口与旧链路仍保持原中文标签，不影响零改动接口。请求侧同时兼容 `question_types=["single_choice"]`
  别名并归一为内部 `单选题`。
- **审核字段必填**：`POST /api/generation/{job_id}/review` 补充 `reviewer` 非空校验（空值返回
  `success=false`，不落库），契约要求的 `question_id` 归属、`decision` 枚举、`reject` 原因校验均已覆盖。
- **分析 force 参数健壮性**：请求体 `force` 支持布尔及字符串 `true/false` 解析，仍支持
  `?force=true`，默认复用已有完成分析。
- **导出闭环**：DOCX 题型标题补充 `single_choice -> 单项选择题` 映射；JSON 导出 `paper` 元数据补充
  `generation_job_id`、`upload_id`、`analysis_id` 追溯字段；导出题目继续过滤 `answer` /
  `explanation_text` / `source` / `source_type` / `generation_status` / `validation_status` /
  `is_placeholder` / `generation_trace` / `review_status` / `review_decision` / `seed_priority` /
  `difficulty_source` / `bloom_level_source` 等内部字段。
- **新增测试**：审核缺 `reviewer` 失败且不改变待审数；`single_choice` 请求别名；v5 批次 `question_type`
  严格等于 `single_choice`；DOCX 导出可打开且题干/参考答案与 JSON 预览一致；JSON 导出保留完整
  `upload_id -> analysis_id -> job_id -> paper_id` 追溯链。

最终验证（Windows Git Bash，64 位 venv Python 3.12）：

```text
OPENAI_API_KEY="" venv/Scripts/python.exe -m pytest tests -q
220 passed, 1 warning in 28.90s

venv/Scripts/python.exe scripts/check_mvp_baseline.py   -> 52 / 52 PASS
venv/Scripts/python.exe utils/hjy-week4/audit_baseline.py -> audit_passed=True
```

冻结文件 SHA256 保持不变：

```text
docs/integration/hjy-week4/mvp/mvp_question_subset_v1.jsonl  a5768efcdddd4e40c4256b13d774ab678c9ca2ce752c1b7ab2358e7950a46dd1
data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl       cef03a7bd04425a07bd36723895d6fa8b06dc1c01fdcfbef93796e57122b88ec
data/frozen/408/mvp/demo_llm_generation_trace_v1.jsonl       ce514274678d877bfc99e8445ac1564bb61772aec0ae6d20be30843aa54625a6
```

## 5. 涉及文件

```text
agent/parse_agent.py
agent/question_agent.py
agent/validate_agent.py
app/exam_analysis.py
app/main.py
app/question_bank.py
app/runtime_store.py
core/generation_fallback.py
core/knowledge_boundary.py
core/week2_models.py
tests/test_agent_pipeline.py
tests/test_knowledge_boundary.py
tests/test_question_agent.py
tests/test_week2_api.py
docs/integration/hjy-week4/mvp/mvp_flow_v5_dyh_integration_record.md
```
