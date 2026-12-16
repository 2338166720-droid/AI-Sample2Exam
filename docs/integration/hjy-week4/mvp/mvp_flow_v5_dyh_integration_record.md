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
- 生成批次初始题目 `review_status=pending`、`review_decision=null`；`validation_status=passed`
  仍只表示自动校验通过。

### 2.3 当前批次审核

- `POST /api/generation/{job_id}/review`
  - 请求字段：`question_id`、`decision`（仅 `approve` / `reject`）、`reason_code`、`comment`、`reviewer`。
  - 校验题目必须属于当前 `job_id`，占位题不可审核；`reject` 必须提供 `reason_code` 或 `comment`。
  - 审核记录写入独立表 `generation_review_records`，同一题多次审核按最新一条生效。
  - 响应返回审核记录、`review_status`（`approved` / `rejected`）与当前批次审核汇总。
- `GET /api/generation/{job_id}`
  - 返回结果叠加当前批次审核状态：每题 `review_status` 为 `approved` / `rejected` / `pending`，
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
200 passed, 1 warning in 58.50s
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

## 4. 涉及文件

```text
agent/parse_agent.py
app/exam_analysis.py
app/main.py
app/question_bank.py
app/runtime_store.py
core/week2_models.py
tests/test_week2_api.py
docs/integration/hjy-week4/mvp/mvp_flow_v5_dyh_integration_record.md
```
