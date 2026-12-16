# Sample2Exam MVP 主链路接口契约 v5

更新时间：2026-12-16  
适用分支：`feature/mvp-wednesday`  
责任人：HJY  
配合文档：`mvp_flow_integration_handoff_v5.md`  
目标：在不改动现有可运行接口的前提下，补齐样卷分析、当前批次审核和个性化组卷的链路契约。

---

## 1. 范围

### 1.1 本轮目标

```text
上传样例卷
→ 样卷分析
→ 薄弱点选择
→ AI 生成候选题
→ 当前批次人工审核
→ 审核通过题进入个性化题池
→ 个性化组卷
→ 导出 DOCX / JSON
```

### 1.2 不改动原则

1. 不重命名现有接口。
2. 不删除现有可用接口。
3. 不修改现有题目 Schema。
4. 不新增综合题能力。
5. 不把内部题库当作用户主流程。
6. 只做向后兼容扩展。

### 1.3 本轮新增能力

| 能力 | 处理方式 |
|---|---|
| 样卷分析 | 新增接口 |
| 分析结果查询 | 新增接口 |
| 当前批次审核 | 新增接口 |
| 个性化组卷按批次过滤 | 向后兼容扩展 |

---

## 2. 核心 ID 链

```text
upload_id
→ analysis_id
→ job_id
→ question_id
→ paper_id
```

| 字段 | 含义 | 产生接口 |
|---|---|---|
| `upload_id` | 一次样例卷上传 | `POST /api/exams/upload` |
| `analysis_id` | 一次样卷分析结果 | `POST /api/exams/{upload_id}/analyze` |
| `job_id` | 一次 AI 生成批次 | `POST /api/generation/request` |
| `question_id` | 一次生成批次内的一道题 | 生成结果 `items[].question_id` |
| `paper_id` | 一次个性化组卷结果 | `POST /api/papers/personalized-preview` |

---

## 3. 统一返回结构

所有 JSON 接口继续沿用现有 `BaseResponse`：

```json
{
  "success": true,
  "data": {},
  "msg": "ok",
  "confidence": 1.0
}
```

失败时：

```json
{
  "success": false,
  "data": null,
  "msg": "明确失败原因",
  "confidence": 0.0
}
```

## 3.1 现有接口零改动核对表

以下接口均为当前 MVP 已有成果。本轮不重命名、不删除、不调整现有调用方式；新增能力只能通过“新增接口”或“可选字段扩展”实现。

| 当前接口 | 当前作用 | 本轮处理 | 兼容性要求 |
|---|---|---|---|
| `POST /api/exams/upload` | 上传 PDF / DOCX，返回 `upload_id` | 保留 | 请求方式、响应字段均不变 |
| `GET /api/questions` | 查询题目列表 | 保留 | 仅继续用于内部题库或管理页，不进入新主流程 |
| `GET /api/questions/facets` | 查询筛选项 | 保留 | 不改变响应结构 |
| `GET /api/generated-questions` | 查询第四周冻结生成题库 | 保留 | 不作为用户主流程入口 |
| `GET /api/generated-questions/facets` | 查询生成题库筛选项 | 保留 | 不改变响应结构 |
| `GET /api/generated-questions/{question_id}` | 查询生成题详情 | 保留 | 不改变响应结构 |
| `GET /api/blueprints` | 查询试卷蓝图 | 保留 | 不改变响应结构 |
| `GET /api/blueprints/{blueprint_id}` | 查询单个蓝图 | 保留 | 不改变响应结构 |
| `GET /api/rag/search` | 检索种子题索引 | 保留 | 不改变响应结构 |
| `GET /api/questions/{question_id}` | 教师查看题目详情 | 保留 | 不改变响应结构 |
| `GET /api/questions/{question_id}/images/{image_index}` | 读取题目图片 | 保留 | 不改变响应结构 |
| `GET /api/reviews/pending` | 查询待审核题目 | 保留 | 继续服务现有审核页兜底 |
| `POST /api/questions/{question_id}/review` | 提交人工审核决定 | 保留 | 继续处理现有冻结题库题 |
| `GET /api/questions/{question_id}/review-history` | 查询审核历史 | 保留 | 不改变响应结构 |
| `POST /api/reviews/blind` | 提交匿名盲评 | 保留 | 不改变响应结构 |
| `GET /api/reviews/blind/summary` | 查询盲评汇总 | 保留 | 不改变响应结构 |
| `GET /api/reviews/blind` | 查询盲评记录 | 保留 | 不改变响应结构 |
| `POST /api/generation/request` | 创建生成任务 | 保留并扩展 | 只新增可选 `upload_id`、`analysis_id` |
| `GET /api/generation/{job_id}` | 查询生成任务 | 保留 | 不改变响应结构 |
| `POST /api/paper/compose-preview` | 按参数生成本地预览卷 | 保留 | 不作为本轮新主流程必经接口 |
| `POST /api/papers/personalized-preview` | 按薄弱知识点生成个性化练习卷 | 保留并扩展 | 只新增可选 `generation_job_id` |
| `GET /api/papers` | 查询已生成试卷 | 保留 | 不改变响应结构 |
| `GET /api/papers/{paper_id}` | 查询试卷详情 | 保留 | 不改变响应结构 |
| `GET /api/papers/{paper_id}/export` | 导出 DOCX / JSON | 保留 | 不改变响应结构 |
| `POST /api/exam/parse` | 样卷解析骨架 | 保留 | 本轮不修改，新分析接口另行新增 |
| `POST /api/question/generate` | 批量生成题目骨架 | 保留 | 本轮不修改 |
| `POST /api/question/validate` | 自动验证题目 | 保留 | 本轮不修改 |
| `POST /api/question/calibrate` | IRT 难度校准 | 保留 | 本轮不修改 |
| `POST /api/paper/compose` | 按蓝图约束组卷 | 保留 | 本轮不修改 |
| `POST /api/quality/report` | 单题质量报告 | 保留 | 不改变响应结构 |
| `POST /api/quality/report/batch` | 批量质量报告 | 保留 | 不改变响应结构 |
| `POST /api/cache/prewarm` | 预热验证与校准缓存 | 保留 | 不改变响应结构 |

新增接口只有 3 个：

```text
POST /api/exams/{upload_id}/analyze
GET  /api/exams/{upload_id}/analysis
POST /api/generation/{job_id}/review
```

扩展字段只有 3 个：

```text
POST /api/generation/request           新增可选 upload_id
POST /api/generation/request           新增可选 analysis_id
POST /api/papers/personalized-preview  新增可选 generation_job_id
```

因此本轮不是重构现有 MVP，而是在当前成果上补齐断点。

---

## 4. 接口契约

### 4.1 上传样例卷

保留现有接口：

```text
POST /api/exams/upload
```

请求：

```http
Content-Type: multipart/form-data
file=<PDF 或 DOCX>
subject=408 计算机学科专业基础
```

响应示例：

```json
{
  "success": true,
  "data": {
    "upload_id": "upload-xxxx",
    "original_name": "2024-408.pdf",
    "stored_name": "xxxx.pdf",
    "size_bytes": 123456,
    "content_type": "application/pdf",
    "subject": "408 计算机学科专业基础",
    "status": "parse_reserved",
    "message": "文件已保存"
  },
  "msg": "ok"
}
```

前端要求：

1. 上传成功后保存 `upload_id`。
2. 展示“进入样卷分析”按钮。
3. 不展示内部存储路径。

---

### 4.2 触发样卷分析

新增接口：

```text
POST /api/exams/{upload_id}/analyze
```

请求：

```json
{
  "force": false
}
```

响应核心字段：

```json
{
  "upload_id": "upload-xxxx",
  "analysis_id": "analysis-xxxx",
  "status": "completed",
  "question_count": 10,
  "question_type_distribution": {
    "single_choice": 10
  },
  "knowledge_point_distribution": [
    {
      "kp_id": "KP-036",
      "kp_name": "进程调度",
      "question_count": 4,
      "ratio": 0.4
    }
  ],
  "difficulty_distribution": {
    "easy": 2,
    "medium": 5,
    "hard": 3
  },
  "style_summary": "该样卷偏应用与分析。",
  "kp_candidates": [
    {
      "kp_id": "KP-036",
      "kp_name": "进程调度",
      "question_count": 4,
      "ratio": 0.4
    }
  ]
}
```

实现要求：

1. 从已上传文件中提取文本。
2. 使用现有 `ParseAgent` 扩展分析能力。
3. `analysis_id` 必须持久化。
4. `kp_id` 必须能命中现有知识点库。
5. 分析失败时返回明确 `msg`，不允许 500。
6. 同一 `upload_id` 默认复用已有分析，`force=true` 才重新分析。

---

### 4.3 查询样卷分析

新增接口：

```text
GET /api/exams/{upload_id}/analysis
```

用途：

1. 页面刷新后恢复分析结果。
2. 支持多次进入分析页。
3. 不重复上传文件。

响应结构与 `POST /api/exams/{upload_id}/analyze` 一致。

---

### 4.4 创建生成任务

保留现有接口：

```text
POST /api/generation/request
```

本轮只做向后兼容扩展，新增可选字段：

```text
upload_id
analysis_id
```

请求示例：

```json
{
  "subject": "408 计算机学科专业基础",
  "question_types": ["单选题"],
  "knowledge_points": ["KP-036", "KP-057"],
  "difficulty": "medium",
  "count": 10,
  "year_from": 2009,
  "year_to": 2025,
  "include_blind_test": false,
  "include_fallback": true,
  "seed": 2026,
  "upload_id": "upload-xxxx",
  "analysis_id": "analysis-xxxx"
}
```

响应核心字段：

```json
{
  "job_id": "generation-xxxx",
  "status": "completed",
  "question_ids": ["GEN-408-xxxx"],
  "items": [],
  "selected_count": 10
}
```

前端要求：

1. 只发送 `question_types=["单选题"]`。
2. 隐藏年份筛选，内部继续使用现有年份范围。
3. `knowledge_points` 必须来自分析结果中的 `kp_candidates`。
4. 生成成功后保存 `job_id`。

---

### 4.5 查询当前生成批次

保留现有接口：

```text
GET /api/generation/{job_id}
```

用途：

1. 审核页读取当前批次。
2. 页面刷新后恢复生成结果。
3. 不依赖前端本地状态。

每道题至少包含：

```text
question_id
stem_text
options
answer
explanation_text
primary_kp_id
primary_kp_name
difficulty
bloom_level
review_status
```

前端禁止展示：

```text
source_type
generation_status
validation_status
is_placeholder
generation_trace
年份
```

---

### 4.6 当前批次审核

新增接口：

```text
POST /api/generation/{job_id}/review
```

请求示例：

```json
{
  "question_id": "GEN-408-xxxx",
  "decision": "approve",
  "reason_code": null,
  "comment": "题目清晰，答案正确。",
  "reviewer": "陈星洁"
}
```

字段规则：

| 字段 | 规则 |
|---|---|
| `question_id` | 必填，必须属于当前 `job_id` |
| `decision` | 只允许 `approve` / `reject` |
| `reason_code` | `reject` 时建议填写 |
| `comment` | `reject` 时必须填写之一 |
| `reviewer` | 必填 |

响应示例：

```json
{
  "success": true,
  "data": {
    "review_id": "review-xxxx",
    "job_id": "generation-xxxx",
    "question_id": "GEN-408-xxxx",
    "decision": "approve",
    "reviewer": "陈星洁"
  },
  "msg": "审核结果已保存"
}
```

实现要求：

1. 不替换现有 `/api/questions/{question_id}/review`。
2. 只审核当前批次内的题。
3. 审核结果持久化。
4. 同一题重复审核时，以最新一次为准。
5. `approved` 题进入个性化组卷候选。
6. `rejected` 题不进入组卷。

---

### 4.7 个性化组卷

保留现有接口：

```text
POST /api/papers/personalized-preview
```

本轮新增可选字段：

```text
generation_job_id
```

请求示例：

```json
{
  "student_id": "demo-student",
  "paper_title": "408 薄弱知识点个性化练习",
  "question_count": 6,
  "total_score": 12,
  "time_limit": 30,
  "weak_knowledge_weights": {
    "KP-036": 1.0,
    "KP-057": 1.0
  },
  "subject": null,
  "only_approved": true,
  "generation_job_id": "generation-xxxx",
  "include_blind_test": false,
  "include_fallback": false,
  "seed": 2026
}
```

实现要求：

1. 不传 `generation_job_id` 时，保持现有行为。
2. 传了 `generation_job_id` 时，只读取该批次题。
3. 只读取 `review_status=approved` 的题。
4. 过滤 `is_placeholder=true`。
5. 结果持久化并返回 `paper_id`。

响应核心字段：

```json
{
  "paper_id": "paper-xxxx",
  "paper_title": "408 薄弱知识点个性化练习",
  "question_count_actual": 6,
  "selected_items": []
}
```

---

### 4.8 导出试卷

保留现有接口：

```text
GET /api/papers/{paper_id}/export
```

查询参数：

```text
format=docx|json
include_answers=true|false
include_rubric=true|false
```

实现要求：

1. 导出只根据 `paper_id` 读取试卷。
2. DOCX 和 JSON 内容必须一致。
3. 导出文件不包含内部调试字段。
4. `paper_id` 不存在时返回明确错误。

---

### 4.9 生成、审核、组卷三段接口联动关系

这三段不能当成三个孤立接口使用，必须通过 `job_id` 串起来：

```text
POST /api/generation/request
→ 返回 job_id

GET /api/generation/{job_id}
→ 读取同一个 job_id 的候选题

POST /api/generation/{job_id}/review
→ 只允许审核同一个 job_id 里的 question_id

POST /api/papers/personalized-preview
→ 使用 generation_job_id 只读取该批次 approved 题
```

关键约束：

1. `POST /api/generation/request` 返回的 `job_id` 是审核页和组卷页的统一入口。
2. `POST /api/generation/{job_id}/review` 不要求生成的题先写入现有冻结题库。
3. 当前批次题可以保存在生成任务结果或批次候选题池中；组卷时必须能通过 `generation_job_id` 找到它们。
4. `POST /api/papers/personalized-preview` 收到 `generation_job_id` 后，只读取该批次 `review_status=approved` 的题。
5. 现有 `POST /api/questions/{question_id}/review` 继续保留，用于冻结题库题；当前批次生成题使用新接口。
6. 如果不传 `generation_job_id`，`POST /api/papers/personalized-preview` 保持现有行为，不得影响旧链路。

接口责任划分：

| 接口 | 负责 |
|---|---|
| `POST /api/generation/request` | 生成候选题，返回 `job_id` |
| `GET /api/generation/{job_id}` | 按批次读取候选题 |
| `POST /api/generation/{job_id}/review` | 按批次保存审核结果 |
| `POST /api/papers/personalized-preview` | 按批次读取 approved 题并组卷 |
| `GET /api/papers/{paper_id}/export` | 根据 `paper_id` 导出与预览一致的文件 |

前端传递关系：

```text
生成页保存 job_id
→ 审核页携带 job_id
→ 审核页对 question_id 提交 approve / reject
→ 组卷页继续携带同一个 job_id
→ 组卷接口使用 generation_job_id=job_id
→ 返回 paper_id
→ 导出页使用 paper_id
```

---

## 5. 前端状态

前端维护：

```json
{
  "flow": {
    "upload_id": "",
    "analysis_id": "",
    "selected_kp_ids": [],
    "job_id": "",
    "paper_id": ""
  }
}
```

页面跳转规则：

| 当前页面 | 下一页 | 必须携带 |
|---|---|---|
| 上传 | 分析 | `upload_id` |
| 分析 | 生成 | `upload_id`、`analysis_id`、`selected_kp_ids` |
| 生成 | 审核 | `job_id` |
| 审核 | 组卷 | `job_id` |
| 组卷 | 导出 | `paper_id` |

---

## 5.1 全流程接口串联表

下表是本轮必须联通的完整接口链。任何一个断点都会导致演示失败。

| 步骤 | 调用方 | 接口 | 必须传入 | 必须返回 | 下一步接口 |
|---:|---|---|---|---|---|
| 1 | 上传页 | `POST /api/exams/upload` | `file`、`subject` | `upload_id` | `POST /api/exams/{upload_id}/analyze` |
| 2 | 分析页 | `POST /api/exams/{upload_id}/analyze` | `upload_id`、`force` | `analysis_id`、`kp_candidates` | `POST /api/generation/request` |
| 3 | 分析页刷新 | `GET /api/exams/{upload_id}/analysis` | `upload_id` | 同步骤 2 | 可继续进入生成 |
| 4 | 生成页 | `POST /api/generation/request` | `analysis_id`、`upload_id`、`selected_kp_ids`、`question_types`、`count` | `job_id`、`question_ids`、`items` | `GET /api/generation/{job_id}` |
| 5 | 审核页 | `GET /api/generation/{job_id}` | `job_id` | `question_ids`、`items` | `POST /api/generation/{job_id}/review` |
| 6 | 审核页 | `POST /api/generation/{job_id}/review` | `job_id`、`question_id`、`decision`、`comment`、`reviewer` | `review_id`、`decision` | `POST /api/papers/personalized-preview` |
| 7 | 组卷页 | `POST /api/papers/personalized-preview` | `generation_job_id`、`only_approved=true`、`weak_knowledge_weights` | `paper_id`、`selected_items` | `GET /api/papers/{paper_id}/export` |
| 8 | 导出页 | `GET /api/papers/{paper_id}/export` | `paper_id`、`format` | DOCX / JSON 文件 | 结束 |

必须联通的 ID 传递关系：

```text
upload_id
→ analysis_id
→ job_id
→ question_id
→ paper_id
```

当前 MVP 已有：

```text
POST /api/exams/upload
POST /api/generation/request
GET  /api/generation/{job_id}
POST /api/papers/personalized-preview
GET  /api/papers/{paper_id}/export
```

本轮必须新增：

```text
POST /api/exams/{upload_id}/analyze
GET  /api/exams/{upload_id}/analysis
POST /api/generation/{job_id}/review
```

本轮必须向后兼容扩展：

```text
POST /api/generation/request           新增 upload_id、analysis_id
POST /api/papers/personalized-preview  新增 generation_job_id
```

只要上述接口按契约实现，并且前端按 ID 链传递，全流程就能联通。

---

## 6. 验收原则

1. 所有现有可用接口不改名、不删除。
2. 所有新增字段必须可选，保证向后兼容。
3. `validation_status=passed` 不等于人工审核通过。
4. `rejected` 题不能进入组卷。
5. `is_placeholder=true` 题不能进入审核、组卷和导出。
6. 导出内容必须与预览一致。
