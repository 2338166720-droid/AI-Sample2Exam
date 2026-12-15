# 第五周 MVP 生成 / 组卷 / 导出接口对接说明（DyH → CxJ）

更新时间：2026-12-15  
负责人：DyH（邓誉华）  
接收人：CxJ（陈星洁）、HJY（胡金燕）  
状态：P5 完成（步骤 3 / 4 / 5），可进入 P6 前后端联调

## 1. 交付范围与接口路径

本阶段按 HJY P4 冻结口径完成：

1. 生成接口三级兜底：`POST /api/generation/request`
2. 约束组卷与严格 `ExamPaper` 接口：`POST /api/paper/compose-preview`、`POST /api/paper/compose`
3. 试卷详情与导出：`GET /api/papers`、`GET /api/papers/{paper_id}`、`GET /api/papers/{paper_id}/export`
4. 导出预留入口：`POST /api/papers/export`

涉及代码文件：

| 文件 | 说明 |
|---|---|
| `app/main.py` | 生成、组卷、试卷持久化、导出、错误兜底 |
| `core/generation_fallback.py` | 三级兜底调度器 |
| `core/week2_models.py` | `GenerationResult.source`、`QuestionDetail.source` |
| `agent/compose_agent.py` | 约束组卷 Agent |
| `core/adapter.py` | `ComposeConstraints` / `extract_compose_constraints` / `allocate_counts` |
| `core/api_models.py` | `ComposePaperRequest` 新增可选 `seed` / `paper_id` |

### 1.1 接口路径冻结说明

任务计划文本提到把 `/api/question/generate` 接成真实链路；HJY P4 交接包
（`P5_交接说明_DyH.md`、`DyH_问题交接说明.md`、`mvp_data_frozen_v1.md`）已明确：

- MVP 主生成链路是 `POST /api/generation/request`；
- 不使用 `POST /api/question/generate`（旧 `MCQuestion` 契约，`options` 为字典）。

因此 P5 真实三级兜底接入的是 `POST /api/generation/request`；
`/api/question/generate` 保持旧接口原状，前端不要把它作为 MVP 主链路。

### 1.2 全局约定

- 示例服务地址：`http://127.0.0.1:8016`（按实际启动端口替换）。
- HTTP 响应统一采用 `BaseResponse`：

```json
{
  "success": true,
  "data": {},
  "msg": "ok",
  "confidence": 0.5
}
```

- 所有响应头返回 `X-Request-ID`；请求可传入同名请求头串联日志。
- 前端以 `success` 作为成功判断，以 `msg` / `data.note` 展示业务信息；
  当前 `BaseResponse` 没有单独的 `code` 字段，错误码按既有 API 规范归类，见第 7 节。
- 数据口径：题库 300 题，占位题 116 题，可用题 184 题，MVP 展示题集 60 题，
  live 缓存题 15 题（独立于 60 题核心集）。
- **所有接口、所有层级都不返回 `is_placeholder=true` 的题目。**

## 2. 生成接口：`POST /api/generation/request`

### 2.1 调用方式

```bash
curl -X POST http://127.0.0.1:8016/api/generation/request \
  -H "Content-Type: application/json" \
  -H "X-Request-ID: demo-generation-001" \
  -d '{
    "subject": null,
    "question_types": ["单选题"],
    "knowledge_points": ["KP-001"],
    "difficulty": "medium",
    "misconception_tag_ids": [],
    "year_from": 2009,
    "year_to": 2025,
    "count": 5,
    "include_blind_test": false,
    "include_fallback": false,
    "seed": 42
  }'
```

固定 demo 入参见 `docs/integration/hjy-week4/mvp/mvp_input_examples_v1.json` 第 1 组。

### 2.2 请求参数（`GenerationConstraints`）

| 字段 | 类型 | 默认/范围 | 说明 |
|---|---|---|---|
| `subject` | string/null | `null` | 学科名，如 `数据结构`、`操作系统`；为空不限制 |
| `question_types` | string[] | `["单选题"]` | MVP 使用 `["单选题"]`；实时 LLM 仅生成单选题 |
| `knowledge_points` | string[] | `[]` | 知识点 ID 或名称，如 `["KP-001"]` |
| `difficulty` | string/null | `null` / `easy\|medium\|hard` | 难度过滤；为空不限制 |
| `misconception_tag_ids` | string[] | `[]` | 误解标签 ID；非空时实时 LLM 跳过并由缓存/冻结题库保证 |
| `year_from` | int | `2009`，范围 2009–2026 | 年份下界，且 `year_from <= year_to` |
| `year_to` | int | `2025`，范围 2009–2026 | 年份上界 |
| `count` | int | `5`，范围 1–20 | 请求题量 |
| `include_blind_test` | bool | `false` | 是否允许 2026 Blind Test 题；MVP 默认 `false` |
| `include_fallback` | bool | `false` | 是否允许规则回退题；MVP 默认 `false`，仍不会返回占位题 |
| `seed` | int/null | `null` | 缓存抽样种子；固定后可复现 |

### 2.3 返回字段

外层为 `BaseResponse`；成功时 `data` 为 `GenerationResult`：

| 字段 | 类型 | 说明 |
|---|---|---|
| `job_id` | string | 生成任务 ID，可用于 `GET /api/generation/{job_id}` |
| `status` | string | `completed` 或 `failed` |
| `mode` | string | `llm_live_generation` / `llm_cache_fallback` / `frozen_bank_retrieval_demo` / `generation_failed` / `generation_error` |
| `source` | string/null | **P5 新增**：本次结果来源 `llm` / `cache` / `frozen`；失败为 `null` |
| `requested` | object | 本次请求的 `GenerationConstraints` 回显 |
| `question_ids` | string[] | 选中题目 ID 列表 |
| `items` | `QuestionDetail[]` | 题目详情列表，`options` 为数组 |
| `selected_count` | int | 实际返回题量（应等于 `items.length`） |
| `retrieval_mode` | string | RAG 检索模式，兼容前端返回 `tfidf_seed_rag` 等 |
| `retrieval_query` | string | 本次检索词 |
| `note` | string | 可直接展示的来源/降级/失败说明 |
| `created_at` | string | 创建时间（UTC ISO 字符串） |

`items[*]` 为 `QuestionDetail`，前端展示关键字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `question_id` | string | 题目唯一 ID |
| `source` | string | **P5 新增**：`llm` / `cache` / `frozen` |
| `source_type` | string | `seed` 或 `kg_rag_generated` |
| `generation_status` | string | 生成题固定 `llm_cached`（沿用 P4 冻结口径） |
| `validation_status` | string | MVP 为 `passed` |
| `is_placeholder` | bool | 恒为 `false` |
| `question_type` | string | 展示为 `单选题` |
| `subject` | string | 学科名 |
| `stem_preview` / `stem_text` | string | 题干摘要 / 完整题干 |
| `options` | array | 4 项 `{label, text}`，`label` 为 A/B/C/D |
| `answer` | string | A/B/C/D |
| `explanation_text` | string | 解析 |
| `primary_kp_id` / `primary_kp_name` | string | 主知识点 |
| `knowledge_points` | array | `{kp_id, kp_name}` 列表 |
| `misconception_tags` | array | `{tag_id, tag_name}` 列表，可为空 |
| `year` / `question_number` | int | 生成题为 `0` |
| `difficulty` / `bloom_level` | string | 展示难度与 Bloom |
| `difficulty_source` / `bloom_level_source` | string | 难度/Bloom 来源标识（`llm_live` / `llm_cached` / `frozen_bank` / `question_bank_v3`） |
| `seed_priority` | string/null | 种子题优先级；生成题为 `null` |
| `review_status` | string | 审核状态；生成/冻结展示默认 `unknown` 或原值 |
| `review_decision` | string/null | 最新教师审核决定 |
| `has_images` / `image_count` / `images_available` | bool / int / bool | 图片标记；生成题为 `false/0/true` |
| `blind_test` | bool | 是否 2026 Blind Test；生成题为 `false` |
| `answer_available` | bool | 答案是否可用；生成/冻结返回 `true` |
| `tags` | string[] | 标签列表；生成题为 `[]` |
| `images` / `image_resources` | array | 图片路径与资源信息；生成题为空数组 |
| `shared_context_id` | string | 共享材料 ID；生成题为空串 |
| `generation_trace` | object/null | 缓存题附带 trace；实时题为 `null`（完整 trace 落盘） |

### 2.4 来源与降级说明

| `source` | `mode` | 典型 `note` | 触发条件 |
|---|---|---|---|
| `llm` | `llm_live_generation` | LLM 实时生成成功。 | 第一级全部题目通过校验 |
| `cache` | `llm_cache_fallback` | LLM 实时生成不可用，已降级为预生成缓存题。 | LLM 失败/超时/校验不通过，且缓存满足条件 |
| `frozen` | `frozen_bank_retrieval_demo` | LLM 与缓存题均不可用，已降级为冻结题库检索结果。 | 前两级不可用或缓存不足 |
| `null` | `generation_failed` | 生成失败：当前约束下没有可用题目，请放宽学科、知识点、难度或年份条件。 | 三级均无结果 |

失败时 HTTP 200，响应为 `success=false`、`data.status=failed`、`data.selected_count=0`、
`data.source=null`，`msg` 与 `data.note` 为可展示中文原因，并带 `request_id`。

查询生成任务：

```bash
curl http://127.0.0.1:8016/api/generation/{job_id}
```

## 3. 三级兜底机制说明

```text
第一级：LLM 实时生成（source=llm）
   ↓ 失败 / 超时 / JSON解析失败 / 结构校验不通过 / 有效题不足 count
第二级：LLM 预生成缓存题（source=cache）
   ↓ 缓存文件不可用 / 占位或无效行 / 约束筛选后不足 count
第三级：冻结题库可用题（source=frozen）
   ↓ 仍无满足约束题目
返回标准失败响应（success=false, data.status=failed）
```

### 3.1 第一级：LLM 实时生成

- 调度器：`core/generation_fallback.py` 的 `GenerationFallback.generate()`；
- 调用：`utils/llm_client.llm_client.call(prompt, system_prompt, json_mode=True)`；
- 生成内容：单题 prompt 要求严格返回 11 个字段的 JSON：`stem_text`、`options`
  （A–D 四项）、`answer`、`explanation_text`、`primary_kp_id`、`primary_kp_name`、
  `subject`、`question_type=single_choice`、`knowledge_points`、`difficulty_level`、
  `bloom_level`；
- 并发：默认最多 4 路并发（`GenerationFallback.max_workers=4`）；
- 只有 `count` 道题全部生成且校验通过才采用 `source=llm`，否则进入第二级；
- 性能参数沿用 P2.1 推荐值：`workers=4`、`timeout=131s`、`max_retry=1`；
- 以下请求跳过实时 LLM（由缓存/冻结题库处理）：
  - `misconception_tag_ids` 非空（实时 11 字段 schema 不绑定误解标签）；
  - `question_types` 不包含单选题；
- 每道实时生成尝试写入运行期 trace 文件，包含 `prompt`（system/user 原文）、
  `raw_response`、`tokens`、`elapsed_seconds`、`validation`、`final_question_id`、
  `cache_source=live`、`used_for_response`；
- 校验失败/超时/异常写入失败样例文件，包含请求摘要、错误、`prompt`、`raw_response`；
- 生成的实时题字段：`source_type=kg_rag_generated`、`generation_status=llm_cached`、
  `validation_status=passed`、`is_placeholder=false`（不新增 `llm_generated` 枚举，
  来源由 `source=llm` 与 trace 区分）。

### 3.2 第二级：LLM 预生成缓存题

- 数据源：`data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl`（15 道 live 缓存题，
  P4 冻结版，不修改、不合并进 60 道核心题集）；
- 永远过滤 `is_placeholder=true`；
- 过滤 `validation_status!=passed`、字段不完整、选项非 A–D 四选项等异常行；
- 按请求的 `subject`、`question_types`、`knowledge_points`、`difficulty`、
  `misconception_tag_ids` 与年份范围筛选（生成题 `year=0` 不参与年份过滤）；
- 满足约束的缓存题数量达到 `count` 时，按 `seed` 抽样（未提供则随机）返回
  `source=cache`；不足 `count` 或缓存不可用时降级到冻结题库；
- 响应 item 中的 `generation_trace` 附带
  `demo_llm_generation_trace_v1.jsonl` 对应 trace。

### 3.3 第三级：冻结题库

- 使用 `FrozenQuestionBank.select_for_generation` 做约束筛选与 RAG 排序；
- 300 题基线中 116 道占位题全部排除，仅使用 184 道可用题；
- 默认排除 `kg_rag_deterministic_fallback`（除非请求 `include_fallback=true`）；
- 按约束最多返回 `count` 道题；返回 `source=frozen`，item 同样带 `source=frozen`。

### 3.4 接口层最终防线与运行期落盘

- `app/main.py` 在写入 `GenerationResult` 前再次过滤 `item.is_placeholder`，
  确保任何层级都不会把占位题返回给前端；
- P3 冻结文件 `data/frozen/408/mvp/*` 保持 P4 原样，P5 运行期数据默认写入：

```text
data/runtime/mvp_generation/p5_live_generation_trace_v1.jsonl
data/runtime/mvp_generation/p5_live_failure_samples_v1.jsonl
```

- 可用环境变量覆盖路径：`A2E_MVP_TRACE_PATH`、`A2E_MVP_FAILURE_PATH`、
  `A2E_MVP_CACHE_PATH`、`A2E_MVP_CACHE_TRACE_PATH`；
- `data/runtime/` 在 `.gitignore` 中，运行期 trace/失败样例不提交。

## 4. 组卷接口

### 4.1 MVP 交互式组卷：`POST /api/paper/compose-preview`

这是前端试卷页/组卷页当前使用的主组卷接口。请求 `ComposeParameters`：

| 字段 | 类型 | 默认/范围 | 说明 |
|---|---|---|---|
| `blueprint_id` | string/null | `null` | 可选 89 套官方蓝图 ID；传入后自动填充题量、题型、难度、年份等 |
| `paper_title` | string | `408 个性化模考卷` | 试卷标题 |
| `total_score` | int | `150`，10–300 | 目标总分 |
| `question_count` | int | `47`，1–100 | 目标题量 |
| `subject_ratios` | object | 四科各 0.25 | 四科题量比例，和需在 1.0±0.02 |
| `question_type_ratios` | object | `{"单选题":0.85,"综合应用题":0.15}` | 中文题型名比例，和需在 1.0±0.02 |
| `difficulty_distribution` | object | `easy:0.30, medium:0.50, hard:0.20` | 难度比例，和需在 1.0±0.02 |
| `knowledge_point_ids` | string[] | `[]` | 知识点 ID 限制/覆盖目标 |
| `year_from` / `year_to` | int | `2009` / `2025`，2009–2026 | 年份范围，`year_from <= year_to` |
| `ratio_basis` | string | `question_count` | `question_count` 或 `score` |
| `score_per_type` | object | `{"单选题":2,"综合应用题":10}` | 各题型分值 |
| `time_limit` | int | `180`，10–600 | 考试时长（分钟） |
| `include_blind_test` | bool | `false` | 是否包含 2026 Blind Test |
| `include_fallback` | bool | `false` | MVP 必须为 `false` |
| `personalization_weights` | object | `{}` | `{kp_id: weight}` 薄弱点加权 |
| `only_approved` | bool | `false` | 仅使用教师审核通过题目 |
| `question_pool_ids` | string[] | `[]` | 显式限定题目池 |
| `use_irt_calibration` | bool | `true` | 是否执行 IRT 难度校准 |
| `seed` | int/null | `null` | 随机种子，固定后结果可复现 |

响应 `data` 为 `ComposeResult`：

| 字段 | 类型 | 说明 |
|---|---|---|
| `paper_id` | string | 试卷 ID，用于 `/api/papers/{paper_id}` 与导出 |
| `paper_title` | string | 试卷标题 |
| `total_score_requested` / `total_score_actual` | int / float | 目标 / 实际总分 |
| `question_count_requested` / `question_count_actual` | int | 目标 / 实际题量 |
| `selected_items` | `QuestionListItem[]` | 选中题目列表，用于试卷页展示和详情入口 |
| `actual_subject_distribution` | object | 实际四科分布 |
| `actual_type_distribution` | object | 实际题型分布 |
| `knowledge_coverage` | string[] | 实际覆盖知识点 |
| `coverage_rate` | float | 知识点覆盖率 0–1 |
| `personalization_weights` | object | 本次个性化权重 |
| `pool_restriction` | string/null | `approved_only` / `explicit_question_pool` / `null` |
| `irt_difficulty_distribution` | object | IRT 校准后的难度分布 |
| `calibration_methods` | string[] | 校准方法 |
| `constraint_report` | object[] | 约束检查列表，元素为 `{name, expected, actual, passed, message}` |
| `notes` | string[] | 约束说明 |
| `created_at` | string | 创建时间 |

- 选题自动过滤 `is_placeholder=true` 与规则回退题，默认从 184 题可用池组卷；
- 题量/总分硬约束不满足时返回 `success=false`，但 `data` 仍保留实际结果和
  `constraint_report` 供前端展示冲突原因；
- 组卷结果会保存到 SQLite，可在 `GET /api/papers` / `GET /api/papers/{paper_id}` 查询并导出。

调用示例（MVP 固定 demo 入参见 `mvp_input_examples_v1.json` 第 3 组）：

```bash
curl -X POST http://127.0.0.1:8016/api/paper/compose-preview \
  -H "Content-Type: application/json" \
  -d '{
    "paper_title": "408 MVP 混合模考卷",
    "total_score": 20,
    "question_count": 10,
    "subject_ratios": {
      "数据结构": 0.25, "计算机组成原理": 0.25,
      "操作系统": 0.25, "计算机网络": 0.25
    },
    "question_type_ratios": {"单选题": 1.0},
    "difficulty_distribution": {"easy": 0.3, "medium": 0.5, "hard": 0.2},
    "knowledge_point_ids": [],
    "year_from": 2009, "year_to": 2025,
    "ratio_basis": "question_count",
    "score_per_type": {"单选题": 2},
    "time_limit": 30,
    "include_blind_test": false,
    "include_fallback": false,
    "seed": 42
  }'
```

### 4.2 严格组卷接口：`POST /api/paper/compose`

请求 `ComposePaperRequest`：

| 字段 | 类型 | 说明 |
|---|---|---|
| `question_pool` | `MCQuestion[]` | 可选；未传或为空时从 184 道可用冻结题库选题 |
| `blueprint` | `ExamBlueprint` | `exam_title`、`total_score`、`total_question_count`、`question_type_ratio`（键为 `single_choice` / `multiple_choice` / `short_answer` 等，和约 1.0）、`knowledge_scope`、`difficulty_distribution`（`easy/medium/hard` 和约 1.0）、`bloom_distribution`（可选）、`time_limit`（可选） |
| `seed` | int/null | 可选随机种子，固定后结果可复现 |
| `paper_id` | string/null | 可选试卷 ID；缺省自动生成 |

响应 `data` 严格为 `ExamPaper`：

| 字段 | 类型 | 说明 |
|---|---|---|
| `paper_id` | string | 试卷 ID |
| `paper_title` | string | 来自 `blueprint.exam_title` |
| `total_score` | int | 蓝图总分 |
| `total_questions` | int | 实际选中题量（题目池不足时小于目标题量） |
| `average_difficulty` | float | 整卷平均难度（easy 0.3 / medium 0.6 / hard 0.9 加权） |
| `questions` | `MCQuestion[]` | 选中题目，`options` 为 `{A,B,C,D}` 字典 |
| `knowledge_coverage` | string[] | 覆盖知识点 |
| `coverage_rate` | float | 覆盖率 0–1 |
| `generate_time` | string | 生成时间 |

组卷规则：

- 自动过滤 `is_placeholder=true` / 规则回退占位题；
- 单选/多选视为选择题族匹配；按题型配额、难度配额选题；
- 同难度内按知识点轮转优先扩大覆盖，并做同难度知识点覆盖修复；
- 题目池不足时降级返回实际题量，不伪造题目；
- 组卷结果持久化，可通过 `GET /api/papers/{paper_id}/export?format=json` 导出。

```bash
curl -X POST http://127.0.0.1:8016/api/paper/compose \
  -H "Content-Type: application/json" \
  -d '{
    "blueprint": {
      "exam_title": "408 约束组卷测试卷",
      "total_score": 16,
      "total_question_count": 8,
      "question_type_ratio": {"single_choice": 1.0},
      "knowledge_scope": [],
      "difficulty_distribution": {"easy": 0.25, "medium": 0.5, "hard": 0.25},
      "time_limit": 30
    },
    "seed": 7,
    "paper_id": "paper-demo-001"
  }'
```

### 4.3 个性化练习：`POST /api/papers/personalized-preview`

请求 `PersonalizedPracticeRequest`：

| 字段 | 类型 | 默认/范围 | 说明 |
|---|---|---|---|
| `student_id` | string | `demo-student` | 学生标识，最长 80 |
| `paper_title` | string | `408 薄弱知识点个性化练习` | 试卷标题 |
| `question_count` | int | `10`，1–30 | 题量 |
| `total_score` | int | `20`，1–100 | 总分 |
| `time_limit` | int | `30`，5–120 | 时长（分钟） |
| `weak_knowledge_weights` | object | `{}` | `{kp_id: weight}`，至少一个有效知识点 ID |
| `subject` | string/null | `null` | 可选学科 |
| `only_approved` | bool | `false` | 仅已审核通过题 |
| `include_blind_test` | bool | `false` | 是否包含 2026 Blind Test |
| `include_fallback` | bool | `false` | MVP 必须为 `false` |
| `seed` | int/null | `null` | 随机种子 |

返回 `data` 为 `ComposeResult`（字段同 4.1）；无可用题目时 `success=false`，
`data.question_count_actual=0`，`msg` 提供原因。

### 4.4 试卷列表与详情

```text
GET /api/papers?limit=20          # 已保存试卷列表（1–100）
GET /api/papers/{paper_id}       # 试卷详情（含 title/parameters/result/created_at）
```

`paper_id` 不存在时返回 `success=false`、`msg="试卷不存在"`。

## 5. 导出接口

### 5.1 实际文件下载：`GET /api/papers/{paper_id}/export`

适用试卷：`compose-preview`、`personalized-preview`、严格 `compose` 生成的已保存试卷。

| 参数 | 位置 | 类型 | 默认 | 说明 |
|---|---|---|---|---|
| `paper_id` | path | string | 必填 | 组卷返回的 `paper_id` |
| `format` | query | string | `docx` | `docx` 或 `json` |
| `include_answers` | query | bool | `false` | 是否包含答案与解析 |
| `include_rubric` | query | bool | `false` | 是否包含综合题评分要点（配合 `include_answers`） |

返回：

- `format=json`：`Content-Type: application/json; charset=utf-8`，文件内容 JSON：
  - `exported_at`、`paper`（`paper_id`、`title`、`parameters`、`result_summary`、`constraint_report`）、`questions`；
  - `include_answers=true` 时增加 `answers` 数组（`question_id`、`answer`、`explanation`）；
  - `questions` 中默认不含 `answer` / `explanation_text`（学生卷安全）。
- `format=docx`：标准 OOXML 文件，`Content-Type: application/vnd.openxmlformats-officedocument.wordprocessingml.document`；
  包含标题、题量/总分/时长、题干、选项、配图位置和可选答案解析/评分要点。
- 导出前再次过滤 `is_placeholder=true`；所有导出写入 `export_artifacts` 并计入指标 `export_total`。

```bash
# JSON（含答案）
curl -L -o paper.json \
  "http://127.0.0.1:8016/api/papers/paper-demo-001/export?format=json&include_answers=true"

# DOCX（学生卷）
curl -L -o paper.docx \
  "http://127.0.0.1:8016/api/papers/paper-demo-001/export?format=docx&include_answers=false"
```

错误：

- 试卷不存在：HTTP 404，`detail="试卷不存在"`；
- 试卷没有可导出题目（含全部为占位题被过滤）：HTTP 422，`detail="试卷没有可导出的题目"`。

### 5.2 导出任务预留：`POST /api/papers/export`

请求 `ExportRequest`：

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `paper_id` | string | 必填 | 试卷 ID |
| `format` | string | `pdf` | `pdf` / `docx` / `json` |
| `include_answers` | bool | `false` | 是否含答案 |
| `include_rubric` | bool | `false` | 是否含评分量规 |

返回 `ExportReservation`：`export_id`、`paper_id`、`status="reserved"`、`format`、
`include_answers`、`include_rubric`、`accepted_formats=["pdf","docx","json"]`、`message`。

> 当前实际文件下载请使用 5.1 的 GET 接口；5.2 用于预留导出任务/兼容旧前端流程。

## 6. 前端联调推荐流程

1. 调用 `POST /api/generation/request`，显示 `note`，根据 `data.source` 展示来源标签：
   `llm=实时生成`、`cache=缓存题`、`frozen=冻结题库`。
2. 遍历 `data.items` 渲染题目卡片；`options` 一定按数组渲染，禁止使用 `options["A"]` 字典访问。
3. 调用 `POST /api/paper/compose-preview` 生成预览卷，展示 `constraint_report` 和
   `question_count_actual` / `total_score_actual`。
4. 用返回 `paper_id` 调用 `GET /api/papers/{paper_id}/export?format=json&amp;include_answers=true`
   与 `format=docx` 下载文件。
5. 如需严格 `ExamPaper` 契约，调用 `POST /api/paper/compose`，`questions` 中 `options` 为字典，
   不要与 `QuestionDetail.options` 数组混用。
6. 每次请求失败检查响应头 `X-Request-ID` 与 `msg` 中的 `request_id`，便于查日志。

## 7. 错误码定义、异常处理与前端展示

当前 `BaseResponse` 没有单独的 `code` 字段；下表沿用 `docs/api_spec.md` 的错误码约定，
并给出当前代码的实际响应形态。前端应以 `success`、`msg`、`data.status`、
`data.constraint_report` 与 HTTP 状态码为准，直接展示中文 `msg` / `data.note`。

| 错误码 | 含义 | 触发场景 | 当前实际响应 | 前端处理建议 |
|---|---|---|---|---|
| 1001 | 参数校验失败 | 请求不符合 Pydantic 约束（比例和偏差、年份范围、题量超界等） | FastAPI 返回 HTTP 422，`detail` 数组 | 提交前做比例/字段校验，展示 `detail` 摘要 |
| 1002 | 蓝图约束不满足 | 组卷预览题量/总分硬约束冲突 | HTTP 200，`success=false`，`data` 仍含 `ComposeResult` 和 `constraint_report` | 展示冲突项，不丢弃 `data` |
| 2001 | LLM 调用失败/超时 | LLM 端点超时、网络错误、JSON 解析或契约校验失败 | 生成接口内部捕获并降级到缓存/冻结题库；不直接返回 500 | 展示来源 `note`，无需报错；仅当全部层级失败才展示失败 |
| 3001 | 题目验证不通过 | LLM 生成题校验失败；缓存/冻结题 `validation_status!=passed` | 自动丢弃并降级；接口不返回未通过题 | 前端无需处理，只展示过滤后结果 |
| 4001 | 组卷失败 | 严格 `/api/paper/compose` 内部异常或题目池不可用 | `success=false`，`data=null`，`msg="组卷失败：..."`；题量不足时仍 `success=true` 且实际题量小于目标 | 展示 `msg` / 实际题量提示 |
| 5000 | 系统内部错误 | 未捕获异常 | 全局异常处理器 HTTP 200：`{success:false,data:null,msg:"服务内部错误：...（request_id=...）"}` | 展示 `msg` 与 request_id |

补充行为：

- 生成接口三级兜底内部所有异常均被捕获（单题异常、JSON 解析异常、文件读取异常、
  调度异常），不会把异常堆栈返回给前端；
- 生成失败标准响应：HTTP 200，`success=false`，`data.status="failed"`、
  `data.source=null`、`data.selected_count=0`、`data.items=[]`；
- `/api/paper/compose` 由 `BaseAgent` 统一捕获超时（30s）与异常并返回标准化失败；
  路由层再捕获一次异常；
- 导出接口文件不存在返回 HTTP 404，无可导出题目返回 HTTP 422；
- 全局中间件会在 `success=false` 的 JSON 响应的 `msg` 末尾追加
  `（request_id=...）`（若尚未包含），前端可直接展示。

## 8. 本地启动与联调步骤

### 8.1 本地启动

```bash
# 1. 进入仓库并使用 64 位 venv Python（Windows Git Bash）
cd c:/Projects/AI-Sample2Exam
venv/Scripts/python.exe --version

# 2. 配置本地密钥：确认 .env 中 OPENAI_API_KEY / OPENAI_BASE_URL（不要提交）
#    config/config.yaml 为本地忽略配置，推荐 llm.workers=4 / timeout=131 / max_retry=1

# 3. 启动后端
venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8016
```

打开：

- 前端页面：`http://127.0.0.1:8016/app/`（静态目录存在时）
- Swagger：`http://127.0.0.1:8016/docs`
- 健康检查：`GET /health`（应返回 300 题基线、184 可用题等字段）

### 8.2 接口联调顺序

```bash
# 健康检查
curl http://127.0.0.1:8016/health

# 生成（示例见第 2 节）
curl -X POST http://127.0.0.1:8016/api/generation/request \
  -H "Content-Type: application/json" \
  -d '{"subject":null,"question_types":["单选题"],"knowledge_points":["KP-001"],"difficulty":"medium","misconception_tag_ids":[],"year_from":2009,"year_to":2025,"count":5,"include_blind_test":false,"include_fallback":false,"seed":42}'

# 组卷预览（示例见第 4.1 节）后保存 paper_id，再导出
curl -L -o exam.json \
  "http://127.0.0.1:8016/api/papers/<paper_id>/export?format=json&include_answers=true"
curl -L -o exam.docx \
  "http://127.0.0.1:8016/api/papers/<paper_id>/export?format=docx&include_answers=true"

# 严格组卷（示例见第 4.2 节）
curl -X POST http://127.0.0.1:8016/api/paper/compose \
  -H "Content-Type: application/json" \
  -d '{"blueprint":{"exam_title":"测试卷","total_score":8,"total_question_count":4,"question_type_ratio":{"single_choice":1.0},"knowledge_scope":[],"difficulty_distribution":{"easy":0.25,"medium":0.5,"hard":0.25},"time_limit":30},"seed":7}'
```

离线回归测试（禁止访问真实 LLM）：

```bash
OPENAI_API_KEY="" venv/Scripts/python.exe -m pytest tests -q
venv/Scripts/python.exe scripts/check_mvp_baseline.py
```

### 8.3 联调验收检查项

1. 生成结果 `is_placeholder` 全部为 `false`，`options` 全部为 4 项数组；
2. `source` 与 `mode` 对应一致，`items[*].source` 与 `data.source` 一致；
3. `selected_count == len(items) == len(question_ids)`；
4. 组卷结果 `selected_items` / `questions` 不含占位题，题量满足或明确提示缺口；
5. 导出 JSON 可解析、`paper.paper_id` 正确；DOCX 可打开且包含标题与题目；
6. 失败时 `success=false`，前端能展示 `msg` / `data.note` 且页面不崩溃。

## 9. 常见问题排查

| 现象 | 可能原因 | 处理 |
|---|---|---|
| 生成接口一直是 `source=cache` 或 `frozen` | 未配置 `OPENAI_API_KEY`、LLM 端点不可达/超时、生成 JSON 校验失败；或请求含 `misconception_tag_ids` / 非单选题 | 查看服务日志与 `data/runtime/mvp_generation/p5_live_failure_samples_v1.jsonl`；本地 `.env`/`config.yaml` 检查模型与超时；标签/题型限制下兜底属预期 |
| `source=frozen` 而期望 `cache` | 请求条件过窄（如 KP-001 + medium + count=5 仅少量缓存命中）或缓存文件缺失 | 放宽知识点/难度/题量，确认 `data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl` 存在且为 15 行冻结版 |
| 返回 `success=false` 且生成提示无可用题目 | 约束下 184 可用题/缓存均无匹配 | 放宽学科、知识点、难度、年份；检查 `is_placeholder` 不可绕过 |
| 请求返回 422 | Pydantic 校验失败：比例和不在 1.0±0.02、`year_from > year_to`、`count` 不在 1–20、题型/难度枚举非法 | 查看 HTTP 422 `detail`，前端按比例校验提示用户 |
| 组卷结果题量/总分与目标不一致 | 题库候选不足或题型分值配置与目标总分冲突 | 查看 `constraint_report` / `notes`；调整题量、题型比例或 `score_per_type` |
| 严格组卷返回 0 题 | 自定义 `question_pool` 全是占位题/题型不匹配 | 传入有效题池或不传 `question_pool` 使用 184 可用池；检查 `is_placeholder` 与题型 |
| 导出返回 404/422 | `paper_id` 不存在（未先组卷或 ID 拼错）；试卷题目全被占位过滤 | 使用组卷响应返回的 `paper_id`；先检查组卷结果 `selected_items` 非空 |
| 下载的是 JSON 文本而不是文件 | 直接把 `POST /api/papers/export` 的 JSON 当文件；或 URL 参数写错 | 实际下载使用 `GET /api/papers/{paper_id}/export?format=json`（或 `docx`），`POST /api/papers/export` 仅预留任务 |
| 测试很慢或卡在真实 LLM | 运行测试时本机 `.env` 配置了密钥且未禁用；或直接运行裸 `pytest` 收集到队友快照目录 | 使用 `OPENAI_API_KEY="" venv/Scripts/python.exe -m pytest tests -q`，不要直接跑裸 `pytest` |
| 冻结 JSONL 哈希变化 | Windows 检出换行符导致 CRLF | 确认 `.gitattributes` 含 `*.jsonl -text`，不要修改冻结文件；用 `sha256sum` 对照 `mvp_data_frozen_v1.md` |
| 生成题 `generation_status` 显示 `llm_cached` 但 `source=llm` | P4 冻结口径固定 `generation_status=llm_cached`，不新增 `llm_generated`；实时来源由 `source` 和 trace 标识 | 前端按 `source` 显示来源；如需改枚举由 HJY 出契约 v2 |
| LLM 端点响应慢 | 实时单题耗时约 30s 量级，最坏超时 131s | 保持 4 并发与 131s 超时；前端加 loading/超时兜底，后端自动降级到缓存/冻结题 |

## 10. 自检结果、已知限制与版本约束

### 10.1 自检结果（2026-12-15）

| 检查项 | 结果 |
|---|---|
| 全量离线测试 `OPENAI_API_KEY="" pytest tests -q` | `188 passed` |
| P0 基准确认 `scripts/check_mvp_baseline.py` | `52 / 52 PASS` |
| 基线审计 `utils/hjy-week4/audit_baseline.py` | `audit_passed=True` |
| 真实 LLM 单题自检（KP-001 / medium / count=1） | `source=llm`，1 题，4 选项，答案 B，`validation_status=passed`，`is_placeholder=false` |
| 离线 LLM 失败 → 缓存自检（count=5） | `source=cache`，5 道，无占位题 |
| 离线缓存不足 → 冻结题库自检（KP-001 / medium / count=5） | `source=frozen`，5 道，无占位题 |
| 误解标签请求自检（MIS-DS-006） | `source=frozen`，标签命中，无占位题 |
| 无满足条件请求 | `success=false`，`status=failed`，`source=null`，中文提示 |
| 严格组卷默认 184 题池自检 | 8 题 / 16 分 / easy2-medium4-hard2，固定 seed 可复现，无占位题 |
| 严格组卷 JSON 导出自检 | `paper_id` 正确，`questions` 4–8 题，`answers` 与含答案参数一致 |
| 冻结文件 SHA256 | 与 P4 `mvp_data_frozen_v1.md` 一致，P3 文件未修改 |

### 10.2 已知限制

1. 15 道缓存题中 `GEN-408-MVP-002` 与 `GEN-408-MVP-003` 语义重复，按 HJY 要求
   保留为 `known_quality_issue`，不修改冻结 v1；后续修复另出缓存 v2。
2. 实时 LLM 生成受端点时延和可用性影响；端点不可用时按链路自动降级，不影响前端页面。
3. 15 道缓存题仅作为生成链路兜底候选，不合并进 60 道 MVP 核心题集；60 题集与 184 可用题
   口径保持 P4 冻结不变。
4. 当前实时 LLM tier 仅生成单选题；含误解标签过滤的请求跳过实时 tier 由缓存/冻结题库保证标签。
5. `/api/question/generate` 是旧 `MCQuestion` 契约，不用于 MVP 主链路。
6. `docs/handoff/`、`AI-Sample2Exam-feature-*` 等交接/参考目录不提交到本分支。
7. 本地 `.env`、`config/config.yaml` 含密钥/本地配置，已忽略，不提交。

### 10.3 相关文档

- P4 数据与字段冻结：`docs/integration/hjy-week4/mvp/mvp_data_frozen_v1.md`
- P4 字段/接口契约：`docs/integration/hjy-week4/mvp/mvp_contract_hjy_to_dyh_cxj_v1.md`
- P5 运行手册：`reports/week4_mvp/llm_pipeline_runbook_v1.md`
- 固定 demo 输入：`docs/integration/hjy-week4/mvp/mvp_input_examples_v1.json`
- 接口规范：`docs/api_spec.md`

