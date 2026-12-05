# 第二周前端接口需求

更新日期：2026-11-28  
负责人：陈星洁  
用途：确认现有接口是否满足第二周上传、题目列表、生成、审核、组卷和导出页面，并为后续迭代预留稳定字段。

## 1. 组卷页面参数

| 参数 | 类型 | 必填 | 页面用途 | 当前 `ExamBlueprint` 是否满足 | 建议接口字段 |
|---|---|---:|---|---|---|
| 试卷标题 | string | 是 | 卷面标题与导出文件名 | 是 | `paper_title` / 现有 `exam_title` |
| 总分 | number | 是 | 硬约束 | 是 | `total_score` |
| 总题量 | integer | 是 | 硬约束 | 是 | `total_question_count` |
| 四科题目分布 | object | 是 | 408 专属结构检查 | 否 | `subject_distribution` |
| 题型比例 | object | 是 | 单选/综合题比例 | 部分 | 现有 `question_type_ratio`，需增加“按题量/按分值”口径 |
| 各题型分值 | object | 是 | 计算实际总分 | 否 | `score_per_type` |
| 难度分布 | object | 是 | 易/中/难结构 | 是 | `difficulty_distribution` |
| Bloom 分布 | object | 否 | 认知层级辅助约束 | 是 | `bloom_distribution` |
| 知识点范围 | string[] | 是 | 优先级与硬性覆盖目标 | 部分 | 现有 `knowledge_scope`，增加 `required_knowledge_point_ids` |
| 年份范围 | `{from,to}` | 否 | 限定可用真题年份 | 否 | `year_range` |
| 是否包含 2026 Blind Test | boolean | 否 | 防止开发调优污染盲测 | 否 | `include_blind_test` |
| 考试时长 | integer | 否 | 卷面与导出 | 是 | `time_limit` |
| 个性化权重 | object | 否 | 学生薄弱点加权 | 否 | `personalization_weights` |
| 随机种子 | integer | 否 | 组卷结果可复现 | 否 | `seed` |

### 当前判断

现有固定 `ExamBlueprint` 不足以完整表达 408 整卷：缺少四科分布、各题型分值、比例口径、年份范围和 Blind Test 开关。胡金燕已提供 89 套扩展 Blueprint，第二周页面可通过 `blueprint_id` 选择并自动填充题量、题型、难度、年份和知识点，再调用附加接口：

```text
POST /api/paper/compose-preview
```

该接口不替换邓誉华冻结的 `/api/paper/compose`，后续评审通过后再决定是否合并请求模型。

## 2. 题目列表页展示字段

| 展示字段 | 当前 `MCQuestion` 是否具备 | 冻结题库是否具备 | 页面用途 |
|---|---|---|---|
| 题目标识 `question_id` | 是 | 是 | 定位、审核、组卷 |
| 年份 | 否 | 是 | 分类与 Blind Test 标识 |
| 原题号 | 否 | 是 | `2025-003` 形式展示 |
| 科目 | 否 | 是 | 四科筛选 |
| 题型 | 是，但枚举不含“综合应用题” | 是 | 题型筛选与显示 |
| 题干 | 是 | 是 | 列表摘要与详情 |
| 选项 | 是，字典格式 | 是，列表格式 | 详情渲染 |
| 答案 | 是 | 是 | 教师详情，不得进入学生列表 |
| 解析 | `analysis` | `explanation_text` | 教师详情 |
| 多知识点 | 否，仅单值 | 是，最多 3 个 | 知识点筛选与诊断 |
| 关键词/误解标签 | 单值 `misconception_tag` | 多个 `tags` | 展示与筛选 |
| 难度 | 三档枚举 | 仅 Gold v2 有可靠难度 | 列表标记与组卷 |
| Bloom 层级 | 是 | 仅 Gold v2 有可靠标注 | 教学分析 |
| 审核状态 | 否 | 原始解析状态 | 状态筛选 |
| 教师审核决定 | 否 | 本地审核表 | 审核队列 |
| 图片及缺图状态 | 否 | 220 个引用已安装，SVG 使用 PNG 预览 | 按题图片渲染 |
| Blind Test 标识 | 否 | 可由年份推导 | 禁止开发调优 |
| 来源网站 | 不应展示 | 原始数据有 URL | 不进入 UI/API 列表 |

### 当前判断

`MCQuestion` 只适合作为出题 Agent 的最小交换模型，不足以直接承担完整题库列表。第二周新增：

```text
GET /api/questions
GET /api/questions/{question_id}
GET /api/questions/facets
```

列表接口不返回答案、解析和来源 URL；详情接口面向教师，返回答案与解析。

第二周增强种子题的 `difficulty_level`、`bloom_level`、`misconception_tag_id` 和 `misconception_tag` 已并入列表视图。

## 3. 审核与导出接口需求

### 3.1 审核

| 需求 | 字段/行为 | 当前状态 |
|---|---|---|
| 待审核队列分页 | `page/page_size`、科目、题型 | 已实现 `/api/reviews/pending` |
| 查看题目与验证证据 | 题干、选项、答案、知识点、验证报告 | 详情已实现；验证 Agent 已接通基础校验 |
| 审核决定 | `approve/reject/return` | 已实现 |
| 拒绝/退回原因 | `reason_code` + 自由文本 | 已实现必填校验 |
| 审核人及时间 | `reviewer/created_at` | 已保存到 SQLite |
| 审核历史 | 按题目倒序返回 | 已实现 |
| 并发覆盖保护 | 题目版本号/更新时间 | **未实现，需补充** |
| 权限控制 | 教师/学生角色 | **未实现账号体系** |

### 3.2 导出

| 需求 | 字段/行为 | 当前状态 |
|---|---|---|
| 绑定组卷版本 | `paper_id` | 已预留 |
| 格式 | `pdf/docx/json` | 已预留格式枚举 |
| 是否含答案 | `include_answers` | 已预留 |
| 是否含评分量规 | `include_rubric` | 已预留 |
| 导出任务状态 | `reserved/processing/completed/failed` | 当前只到 `reserved` |
| 文件地址与过期时间 | `download_url/expires_at` | **后续实现** |
| 版本与操作人追溯 | `paper_version/exported_by` | **后续实现** |

```text
POST /api/papers/export
```

该路由当前只创建导出预留记录，不伪造真实 PDF/DOCX 文件。

## 4. 分页、筛选与排序

### 4.1 分页

- `page`：从 1 开始，默认 1。
- `page_size`：默认 20，最大 100。
- 响应必须返回 `total/page/page_size/pages`。
- 审核队列与题目列表都不得一次返回 846 题。

### 4.2 筛选项

| 参数 | 类型 | 说明 |
|---|---|---|
| `subject` | string | 408 四科 |
| `question_type` | string | 单选/综合题 |
| `year_from/year_to` | integer | 年份范围 |
| `knowledge_point` | string | KP ID 或名称 |
| `search` | string | 题干、标签和知识点检索 |
| `review_status` | string | 原始解析/Gold 等数据状态 |
| `has_images` | boolean | 含图/无图 |
| `difficulty` | string | easy/medium/hard；仅 Gold 有可靠值 |
| `sort` | string | 年份、科目、审核状态升降序 |

### 4.3 交互预留

- 筛选条件应可组合并保留在 URL 查询参数中。
- 修改筛选后回到第 1 页。
- 翻页只替换列表区，不重新加载整个应用。
- 空结果显示明确文案，不能显示为错误。
- 含图题缺资源时显示“缺图”标记，不展示破图。
- 2026 Blind Test 默认展示但不得默认参与生成和组卷。

## 5. 第二周新增接口

| 路径 | 方法 | 用途 |
|---|---|---|
| `/api/exams/upload` | POST | 保存 PDF/DOCX 样例卷 |
| `/api/questions` | GET | 分页筛选题目列表 |
| `/api/questions/facets` | GET | 科目、题型、年份和知识点筛选项 |
| `/api/questions/{id}` | GET | 教师题目详情 |
| `/api/reviews/pending` | GET | 待审核队列 |
| `/api/questions/{id}/review` | POST | 提交审核决定 |
| `/api/questions/{id}/review-history` | GET | 审核历史 |
| `/api/generation/request` | POST | 创建生成任务 |
| `/api/generation/{job_id}` | GET | 返回任务与结果 |
| `/api/paper/compose-preview` | POST | 第二周组卷参数预览 |
| `/api/papers/export` | POST | 导出接口预留 |
| `/api/blueprints` | GET | 查询 89 套官方试卷蓝图 |
| `/api/blueprints/{id}` | GET | 查询单个蓝图 |
| `/api/rag/search` | GET | 检索 100 条种子题 RAG 语料 |

这些接口是 **附加接口**，不修改第一周冻结的 5 个业务接口路径与签名。

## 6. 需要后端负责人确认的事项

1. `BaseResponse` 是否增加 `code` 与 `request_id`；当前只有 `success/msg/confidence`。
2. 是否为完整题库新增 `QuestionView`，而不是强行把所有字段塞入 `MCQuestion`。
3. 是否把 `/api/paper/compose-preview` 的参数合并进 `ExamBlueprint` v2。
4. 审核记录是否需要题目版本号，避免两人同时修改。
5. 导出采用同步下载还是异步任务。
6. 学生端接口必须在提交前隐藏 `answer/analysis/images` 中的解析图。

