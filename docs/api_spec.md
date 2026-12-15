# AI-Sample2Exam 接口规范文档

## 1. 接口分层设计
### 1.1 内部 Python 函数接口（模块间调用）
所有 Agent 模块必须遵循统一的函数签名规范，保证模块间可无缝替换与联调。

#### 统一约定
- 每个 Agent 对外暴露 un() 方法
- 入参：对应 Pydantic 请求模型
- 返回值：BaseResponse 统一结构
- 所有异常必须捕获，包装为 success=False 的返回，禁止抛出未处理异常
- 所有调用必须接入 utils.logger 日志组件

#### 示例规范
`python
class QuestionAgent:
    def run(self, req: GenerateQuestionRequest) -> GenerateQuestionResponse:
        # 业务逻辑
        pass
### 1.2 对外 HTTP 接口（前端对接）

- 基于 FastAPI 实现，RESTful 风格
- 统一前缀：/api/
- 统一返回格式：BaseResponse
- 自动生成 Swagger 文档：http://localhost:8000/docs
- 请求 ID：响应头返回 `X-Request-ID`；前端可传入同名请求头用于全链路日志串联
- 结果缓存：验证 / 校准请求支持可选字段 `use_cache`（默认 `true`，传 `false` 可单次关闭）

## 2. 统一返回格式

所有接口响应结构一致：

`
{
    "success": true,
    "data": {},
    "msg": "ok",
    "confidence": 0.92
}
`

表格

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| success | bool | 请求是否成功 |
| data | object | 返回数据，失败时可为 null |
| msg | string | 状态说明，失败时为错误原因 |
| confidence | float | 结果置信度，0-1，可选 |

## 3. 接口清单

表格

| 接口路径 | 方法 | 功能 | 对应 Agent |
| --- | --- | --- | --- |
| /health | GET | 服务健康检查 | - |
| /api/exam/parse | POST | 解析样例卷，生成试卷蓝图 | 解析 Agent |
| /api/question/generate | POST | 按约束批量生成题目 | 出题 Agent |
| /api/question/validate | POST | 多维度自动验证题目 | 验证 Agent |
| /api/question/calibrate | POST | IRT 难度参数校准 | 校准 Agent |
| /api/paper/compose | POST | 按蓝图约束组卷，返回严格 `ExamPaper` | 组卷 Agent |
| /api/quality/report | POST | 单题质量报告（验证+校准+审核标记） | 质量流水线 |
| /api/quality/report/batch | POST | 批量质量报告 | 质量流水线 |

## 3.2 第四周 MVP 主链路接口

第四周 MVP 以下列接口为主链路；其中 `/api/question/generate` 是旧接口，当前 MVP 不使用。

| 接口路径 | 方法 | 功能 | 说明 |
|---|---|---|---|
| `/api/questions` | GET | 题目分页查询 | 默认过滤占位题 |
| `/api/questions/facets` | GET | 题目筛选项与统计 | 供前端筛选 |
| `/api/generation/request` | POST | 按约束检索/生成题目 | MVP 主生成链路 |
| `/api/paper/compose-preview` | POST | 扩展约束组卷预览 | MVP 组卷链路 |
| `/api/papers/personalized-preview` | POST | 按薄弱知识点出个性化练习卷 | 个性化演示 |
| `/api/papers/{paper_id}/export` | GET | 导出 DOCX / JSON | MVP 导出链路 |

`POST /api/generation/request` 使用 `GenerationConstraints`，MVP 关键字段：

```json
{
  "subject": null,
  "question_types": ["单选题"],
  "knowledge_points": ["KP-001"],
  "difficulty": "medium",
  "year_from": 2009,
  "year_to": 2025,
  "count": 5,
  "include_fallback": false
}
```

### 3.2.1 MVP 题目筛选（P2.2）

`GET /api/questions`、`GET /api/questions/facets`、`GET /api/questions/{question_id}` 支持 `mvp_only`：

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `mvp_only` | bool | `true` 时只返回 HJY 冻结的 60 道 MVP 题集（`docs/integration/hjy-week4/mvp/mvp_question_subset_v1.jsonl`） |
| `difficulty` | string | `easy` / `medium` / `hard` |
| `bloom_level` | string | `remember` / `understand` / `apply` / `analyze` / `evaluate` / `create` |

- 默认不传 `mvp_only` 时保持 184 道可用题口径；
- `facets` 额外返回 `difficulty_levels` 与 `bloom_levels`；
- `GET /api/questions/{id}?mvp_only=true` 对不在 MVP 题集中的题目返回 `success=false`；
- 所有 MVP 查询均过滤 `is_placeholder=true`，且数据满足 `validation_status=passed`；
- LLM 三级兜底（实时生成 → 缓存题 → 冻结题库）见 `reports/week4_mvp/llm_pipeline_runbook_v1.md`。

`/api/question/generate` 仍保留为旧契约：

1. 它当前只接受 `QuestionType.MULTIPLE_CHOICE`。
2. 返回的是 `MCQuestion.options` 字典结构。
3. MVP 数据与前端展示链路使用 `QuestionDetail.options` 数组结构。
4. 两套结构不要混用。

### 3.2.2 约束组卷与导出（步骤 4）

严格组卷接口：

```text
POST /api/paper/compose
```

请求 `ComposePaperRequest` 字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `question_pool` | `MCQuestion[]` | 可选；未传或为空时从 184 道可用冻结题库选题 |
| `blueprint` | `ExamBlueprint` | 题型比例、难度分布、知识点范围、题量、总分等约束 |
| `seed` | int/null | 可选随机种子，固定后结果可复现 |
| `paper_id` | string/null | 可选试卷 ID，缺省自动生成 |

- 自动过滤 `is_placeholder=true` 与规则回退占位题，仅从 184 道可用题选题；
- 按题型族（单选/多选视为选择题族）、难度配额和知识点轮转选题；
- `data` 严格返回 `ExamPaper`；题目池不足时返回实际题量，不伪造题目；
- 组卷结果会持久化，可导出：

```text
GET /api/papers/{paper_id}/export?format=json&include_answers=true
GET /api/papers/{paper_id}/export?format=docx&include_answers=true&include_rubric=true
```

- `POST /api/papers/export` 保留导出任务预留入口（支持 `json` / `docx` / `pdf` 预约）；
- 交互式组卷预览继续使用 `POST /api/paper/compose-preview`，保留 `constraint_report`、
  `irt_difficulty_distribution`、`selected_items`、`question_count_requested/actual`
  和 `total_score_requested/actual` 扩展字段，不加入严格 `ExamPaper`。

## 3.1 质量报告接口（第三周新增）

质量报告 = 多维度验证 + IRT 难度校准 + 审核标记，串联为一次调用。

- 请求 `POST /api/quality/report`：`{ "question": MCQuestion, "question_pool": [MCQuestion]? }`
- 请求 `POST /api/quality/report/batch`：`{ "questions": [MCQuestion] }`

返回 `BaseResponse`，`data` 为质量报告（批量接口为列表）：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| question_id | string | 题目 ID |
| review_status | string | `valid` / `pending_review` / `invalid`（第四周起统一） |
| combined_confidence | float | 综合置信度（0~1，≥0.8 为 valid，0.6~0.8 为 pending_review） |
| validation_report | object | 多维度验证报告（ValidationReport） |
| difficulty_params | object/null | IRT 难度参数（验证失败时为 null） |
| fail_reasons | string[] | 失败原因清单 |
| pipeline_steps | string[] | 已执行步骤，如 ["validation", "calibration"] |

流程：Schema 校验 → 业务规则校验 → 语义查重 → 难度校准 → 审核标记；验证失败的题目不进入校准，直接返回 `review_status=invalid`。

## 3.2 严格组卷接口

`POST /api/paper/compose`

请求字段：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `question_pool` | `MCQuestion[]` | 是 | 候选题目池，占位题会被排除 |
| `blueprint` | `ExamBlueprint` | 是 | 题型、难度、知识点范围和题量约束 |
| `seed` | `int?` | 否 | 固定后选题顺序可复现 |
| `paper_id` | `string?` | 否 | 指定试卷 ID；缺省自动生成 |

返回 `BaseResponse.data` 严格为 `ExamPaper`：

```text
paper_id / paper_title / total_score / total_questions /
average_difficulty / questions / knowledge_coverage /
coverage_rate / generate_time
```

交互式组卷页仍使用 `/api/paper/compose-preview`，因为它还需要
`selected_items`、`constraint_report`、`irt_difficulty_distribution` 和
实际/请求题量等展示字段；这些扩展字段不加入严格 `ExamPaper`。

## 3.3 前端集成接口（CxJ）

| 接口 | 方法 | 功能 |
|---|---|---|
| `/api/questions` | GET | 题目分页、筛选；默认 184 道可用题 |
| `/api/generated-questions` | GET | 生成题库分页、筛选；支持 `is_placeholder` |
| `/api/paper/compose-preview` | POST | 扩展约束组卷并持久化 |
| `/api/papers/{paper_id}/export` | GET | 实际导出 DOCX / JSON |
| `/api/reviews/blind` | POST | 匿名整卷盲评 |
| `/api/reviews/blind/summary` | GET | 盲评均值和建议分布 |
| `/api/metrics/dashboard` | GET | 运行指标面板 |
| `/api/metrics/questions/summary` | GET | v3.3 生成题库指标 |
| `/api/metrics/experiment` | GET | ExperimentMetrics 统一实验指标 |
| `/api/metrics/stage4.csv` | GET | 阶段实验表 |
| `/api/cache/prewarm` | POST | 预热演示题目缓存 |

筛选规则：

- 默认排除 `kg_rag_deterministic_fallback`；
- 默认排除 `is_placeholder=true`；
- `include_fallback=true` 查看完整 300 题；
- `is_placeholder=true` 单独筛选 116 道占位题；
- 指标总量保持 300，默认可用题为 184。

## 4. 统一错误码规范

表格

| 错误码 | 含义 | 触发场景 |
| --- | --- | --- |
| 1001 | 参数校验失败 | 输入不符合 Pydantic 模型约束 |
| 1002 | 蓝图约束不满足 | 生成结果不符合试卷蓝图要求 |
| 2001 | 大模型调用失败 | LLM 接口异常、重试耗尽 |
| 3001 | 题目验证不通过 | 未通过自动验证，不可进入后续流程 |
| 4001 | 组卷失败 | 题目池不足，无法满足约束条件 |
| 5000 | 系统内部错误 | 未知异常 |

## 5. 开发协作约定

1. 新增 / 修改接口必须先更新本文档与 core/api_models.py，同步评审后再开发
2. 前端开发基于当前接口契约进行，数据结构以 Pydantic 模型为准
3. 业务逻辑实现后，替换接口桩内的占位返回即可，接口签名保持不变
4. 所有接口必须记录请求、响应、耗时日志，便于排查问题
