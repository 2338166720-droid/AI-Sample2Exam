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
| review_status | string | `valid` / `pending_review` / `invalid`（第四周起统一） |
| combined_confidence | float | 综合置信度（0~1，≥0.8 为 valid，0.6~0.8 为 pending_review） |
| validation_report | object | 多维度验证报告（ValidationReport） |
| difficulty_params | object/null | IRT 难度参数（验证失败时为 null） |
| fail_reasons | string[] | 失败原因清单 |
| pipeline_steps | string[] | 已执行步骤，如 ["validation", "calibration"] |

流程：Schema 校验 → 业务规则校验 → 语义查重 → 难度校准 → 审核标记；验证失败的题目不进入校准，直接返回 `review_status=invalid`。

## 3.2 组卷接口（第四周步骤 D）

- 请求 `POST /api/paper/compose`：`ComposePaperRequest`

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| question_pool | MCQuestion[] | 是 | 候选题目池 |
| blueprint | ExamBlueprint | 是 | 试卷蓝图（题型比例、难度分布、知识点范围、题量、总分） |
| seed | int/null | 否 | 随机选题种子；固定后组卷结果可复现 |
| paper_id | string/null | 否 | 试卷 ID；缺省自动生成 |

- 返回 `BaseResponse`，`data` 为 `ExamPaper`：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| paper_id | string | 试卷 ID |
| paper_title | string | 试卷标题（取蓝图 `exam_title`） |
| total_score | int | 试卷总分 |
| total_questions | int | 实际题量 |
| average_difficulty | float | 整卷平均难度（easy 0.3 / medium 0.6 / hard 0.9 加权） |
| questions | MCQuestion[] | 题目列表，按难度、知识点排序 |
| knowledge_coverage | string[] | 覆盖知识点清单 |
| coverage_rate | float | 相对蓝图知识点范围的覆盖率 |

选题策略：题型配额 → 知识点范围 → 逐难度配额（同难度内轮转知识点）→ 同难度交换补齐覆盖。题目池不足或难度配额不可满足时，返回实际选中的题量并在日志中记录缺口，不返回半成品错误。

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
