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

所有 HTTP 响应额外返回 `X-Request-ID`。请求可主动传入该头，后端会原样继承；未传时自动生成。请求失败时 `msg` 或前端错误信息应包含该 ID。

## 3. 接口清单

表格

| 接口路径 | 方法 | 功能 | 对应 Agent |
| --- | --- | --- | --- |
| /health | GET | 服务健康检查 | - |
| /api/exam/parse | POST | 解析样例卷，生成试卷蓝图 | 解析 Agent |
| /api/question/generate | POST | 按约束批量生成题目 | 出题 Agent |
| /api/question/validate | POST | 多维度自动验证题目 | 验证 Agent |
| /api/question/calibrate | POST | IRT 难度参数校准 | 校准 Agent |
| /api/paper/compose | POST | 按蓝图约束组卷 | 组卷 Agent |
| /api/quality/report | POST | 单题质量报告（验证+校准+审核标记） | 质量流水线 |
| /api/quality/report/batch | POST | 批量质量报告 | 质量流水线 |

## 3.1 质量报告接口（第三周新增）

质量报告 = 多维度验证 + IRT 难度校准 + 审核标记，串联为一次调用。

- 请求 `POST /api/quality/report`：`{ "question": MCQuestion, "question_pool": [MCQuestion]? }`
- 请求 `POST /api/quality/report/batch`：`{ "questions": [MCQuestion] }`

返回 `BaseResponse`，`data` 为质量报告（批量接口为列表）：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| question_id | string | 题目 ID |
| review_status | string | `valid` / `pending_review` / `invalid` |
| confidence_level | string | `high` / `medium` / `low` |
| combined_confidence | float | 综合置信度；≥0.8 为 valid，0.8 以下进入 pending_review |
| validation_report | object | 多维度验证报告（ValidationReport） |
| difficulty_params | object/null | IRT 难度参数（验证失败时为 null） |
| fail_reasons | string[] | 失败原因清单 |
| warnings | string[] | 需要关注但不阻断的问题 |
| notices | string[] | 已知基线提示，不计失败 |
| pipeline_steps | string[] | 已执行步骤，如 ["validation", "calibration"] |
| elapsed_time | float | 本次流水线耗时（秒） |

流程：Schema 校验 → 业务规则校验 → 语义查重 → 难度校准 → 审核标记；验证失败的题目不进入校准，直接返回 `review_status=invalid`。

## 3.2 第四周新增接口（导出、盲评与阶段实验）

| 接口路径 | 方法 | 功能 |
|---|---|---|
| `/api/papers/{paper_id}/export` | GET | 实际生成并下载 DOCX 或 JSON 试卷 |
| `/api/reviews/blind` | POST | 提交匿名整卷盲评 |
| `/api/reviews/blind` | GET | 查询匿名盲评记录 |
| `/api/reviews/blind/summary` | GET | 查询盲评均值和建议分布 |
| `/api/metrics/stage4.csv` | GET | 导出第四周阶段实验表 |
| `/api/metrics/experiment` | GET | 按邓誉华 `ExperimentMetrics` 口径输出批量实验指标 |
| `/api/cache/prewarm` | POST | 预热验证与校准缓存 |
| `/api/generated-questions` | GET | 分页筛选 300 题冻结生成题库 |
| `/api/generated-questions/facets` | GET | 查询生成题库筛选项 |
| `/api/generated-questions/{question_id}` | GET | 查询生成题详情 |

主题目列表读取：

```text
data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl
```

生成题库页面和题目详情读取：

```text
data/frozen/408/question_bank_v3/408_question_bank_v3.csv
```

指标面板优先读取：

```text
data/frozen/408/question_bank_v3/408_generation_metrics_v3_summary.json
```

智能体校验以原始 300 题为唯一输入：

```text
data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl
```

当前生成题题型为 `single_choice`。zip 中的 `408_question_bank_v3_dyh_mc_compatible.json` 是旧版 `multiple_choice` 兼容文件，已弃用，不得作为正式基线。

第四周统一为 6 类失败原因：

- `schema_error`：Schema、格式或题干可解性错误；
- `answer_error`：答案、解析冲突或解析缺失；
- `knowledge_mismatch`：知识点不在库内或误解标签仍是模板；
- `semantic_duplicate`：语义重复；
- `option_conflict`：选项冲突、歧义或干扰项偏离；
- `code_run_error`：编程题运行错误。

固定接口路径和请求模型不变，前端按 `fail_categories` 动态展示。

题目列表和生成题库接口默认排除
`source_type=kg_rag_deterministic_fallback`，因此演示口径为 184 题：

- 种子题 100；
- 非回退生成题 84。

显式传入 `include_fallback=true` 时才返回完整 300 题。组卷和题目生成的候选池也默认排除 116 道确定性回退题。

题目列表和生成题库接口支持：

```text
is_placeholder=true
```

用于只查询占位题。默认请求以及 `is_placeholder=false` 都会排除占位题；显式查询占位题时允许同时查看其回退来源。当前 116 道回退题全部标记为占位题，其中 9 道是优先修复候选，因此默认可见数量仍为 184。

验证、校准和质量报告接口支持 `use_cache`，默认开启。缓存为进程内 LRU，最多 1000 条、TTL 1800 秒。

`ValidationReport.notices` 不计入失败率或 `warnings`；`warning` 与 `hard fail` 才进入问题统计。

文件下载接口直接返回文件流，不使用 `BaseResponse`；下载失败时返回 `404` 或 `422`。

试卷导出参数：

- `format`：`docx` 或 `json`；
- `include_answers`：是否包含参考答案和解析；
- `include_rubric`：是否在开放题答案中包含评分要点。

盲评字段：

- `paper_id`、`reviewer_alias`、`familiarity`；
- `structure_similarity`、`clarity`、`difficulty_fit`、`item_quality`、`overall_acceptance`，均为 1—5 分；
- `recommendation`：`accept`、`revise`、`reject`；
- `comment`：可选匿名文字意见。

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
