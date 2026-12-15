# MVP Contract HJY to DyH and CxJ v1

更新时间：2026-12-15
负责人：HJY  
状态：P4 字段契约冻结
适用范围：Wednesday MVP

## 1. 数据文件

MVP 题集：

```text
docs/integration/hjy-week4/mvp/mvp_question_subset_v1.jsonl
```

LLM live 缓存题与 trace：

```text
data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl
data/frozen/408/mvp/demo_llm_generation_trace_v1.jsonl
```

口径说明：

1. MVP 核心题集固定为 60 道，不包含 15 道 live 缓存题。
2. live 缓存题是 P5 生成链路的演示兜底候选，不合并进 MVP 核心题集。
3. 缓存题必须能通过 trace 中的 `prompt`、`raw_response` 和 `cache_source=live` 追溯。

统一约定：

1. `id` 与 `question_id` 一致。
2. `stem_text` 与 `stem` 一致。
3. `explanation_text` 与 `analysis` 一致。
4. `options` 是数组，不是对象。
5. `is_placeholder` 必须为 `false`。
6. `validation_status` 必须为 `passed`。
7. `source_type` 只允许 `seed` 或 `kg_rag_generated`。

## 2. 题目字段契约

### 列表展示字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `question_id` | string | 题目唯一 ID |
| `id` | string | 与 `question_id` 一致 |
| `year` | int | 年份；生成题可能为 0 |
| `question_number` | int | 题号；生成题可能为 0 |
| `subject` | string | 学科名 |
| `question_type` | string | 数据文件统一为 `single_choice` |
| `stem_text` | string | 题干纯文本 |
| `stem` | string | `stem_text` 的兼容别名 |
| `options` | array | 四个选项，元素为 `{label,text}` |
| `answer` | string | A/B/C/D |
| `explanation_text` | string | 解析纯文本 |
| `analysis` | string | `explanation_text` 的兼容别名 |
| `primary_kp_id` | string | 主知识点 ID |
| `primary_kp_name` | string | 主知识点名 |
| `knowledge_points` | array | `{kp_id,kp_name}` 列表 |
| `knowledge_point_ids` | array | 主知识点 ID 列表 |
| `difficulty` | number/null | 数值难度 |
| `difficulty_level` | string | `easy/medium/hard` |
| `bloom_level` | string | `remember/understand/apply/analyze` |
| `source_type` | string | `seed` 或 `kg_rag_generated` |
| `generation_status` | string | 生成状态 |
| `validation_status` | string | 验证状态，MVP 中为 `passed` |
| `is_placeholder` | bool | MVP 中必须为 `false` |
| `misconception_tag_id` | string/null | 可选误解标签 ID；未绑定时为 `null` |
| `misconception_tag` | string/null | 可选误解标签名；未绑定时为 `null` |

生成缓存题固定口径：

| 字段 | 冻结值 |
|---|---|
| `source_type` | `kg_rag_generated` |
| `generation_status` | `llm_cached` |
| `validation_status` | `passed` |
| `is_placeholder` | `false` |

说明：P4 不新增 `llm_generated` 枚举。live 生成来源由 trace 的 `cache_source=live` 追溯。

60 道 MVP 核心题集另外保留 4 个前后端兼容字段：`answer_available`、`images`、`shared_context_id`、`tags`。  
这些字段供现有前端与后端读取；P5 缓存题不需要输出。

## 3. 生成接口契约

MVP 主链路端点：

```text
POST /api/generation/request
```

这个接口当前已经在前端使用，并返回 `GenerationResult`。  
MVP 阶段以它为主生成/检索链路；P5 再由 DyH 在该链路外层接入：

```text
LLM 实时生成 → LLM 缓存题 → 冻结题库
```

不要使用：

```text
POST /api/question/generate
```

原因：当前后端只接受 `QuestionType.MULTIPLE_CHOICE`，会拒绝 `single_choice`。  
这是旧链路限制，不是 MVP 数据口径问题。

请求字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `subject` | string/null | 可选学科名 |
| `question_types` | string[] | MVP 使用 `["单选题"]` |
| `knowledge_points` | string[] | 知识点 ID 或名称 |
| `difficulty` | string | `easy/medium/hard` |
| `count` | int | 1–20 |
| `misconception_tag_ids` | string[] | 可选误解标签 ID |
| `year_from` / `year_to` | int | 年份范围 |
| `include_blind_test` | bool | MVP 默认 `false` |
| `include_fallback` | bool | MVP 默认 `false` |
| `seed` | int/null | 可选随机种子 |

返回字段：

| 字段 | 说明 |
|---|---|
| `job_id` | 生成任务 ID |
| `status` | `completed/failed` |
| `question_ids` | 选中题目 ID |
| `items` | `QuestionDetail` 列表 |
| `selected_count` | 实际数量 |
| `retrieval_mode` | 检索模式 |
| `retrieval_query` | 检索词 |
| `note` | 说明信息 |

注意：  
`/api/generation/request` 返回的 `items` 是题目展示/组卷链路使用的 `QuestionDetail`，其中 `options` 是数组。  
`/api/question/generate` 返回的是旧 `MCQuestion`，其中 `options` 是字典。两者不要混用。

## 4. 组卷接口契约

端点：

```text
POST /api/paper/compose-preview
```

请求字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `paper_title` | string | 试卷标题 |
| `total_score` | int | 总分 |
| `question_count` | int | 题目数量 |
| `subject_ratios` | object | 学科比例 |
| `question_type_ratios` | object | 题型比例，MVP 使用 `{"单选题":1.0}` |
| `difficulty_distribution` | object | `{easy,medium,hard}` 比例 |
| `knowledge_point_ids` | string[] | 知识点过滤 |
| `year_from` / `year_to` | int | 年份范围 |
| `ratio_basis` | string | `question_count` 或 `score` |
| `score_per_type` | object | 题型分值 |
| `time_limit` | int | 考试时长 |
| `include_fallback` | bool | MVP 必须为 `false` |

注意：`ComposeParameters.question_type_ratios` 当前使用中文题型名，例如 `单选题`。  
`GenerateQuestionRequest.question_type` 使用 `single_choice`。

## 5. 个性化练习契约

端点：

```text
POST /api/papers/personalized-preview
```

请求字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `student_id` | string | 学生 ID |
| `paper_title` | string | 试卷标题 |
| `question_count` | int | 题目数量 |
| `total_score` | int | 总分 |
| `time_limit` | int | 时长 |
| `weak_knowledge_weights` | object | `{kp_id: weight}` |
| `subject` | string/null | 可选学科 |
| `include_fallback` | bool | MVP 必须为 `false` |

## 6. 硬性约束

1. 所有 MVP 链路必须过滤 `is_placeholder=true`。
2. 所有 MVP 题集必须 `validation_status=passed`。
3. `question_id` 必须唯一。
4. `options` 必须是四个元素。
5. 答案必须是 A/B/C/D。
6. `stem_text`、`explanation_text`、`primary_kp_id`、`primary_kp_name`、`difficulty_level`、`bloom_level` 不得为空。
7. DyH 和 CxJ 不得私自修改字段名。
8. 字段冲突由 HJY 仲裁。
