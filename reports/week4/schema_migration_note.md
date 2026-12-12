# Schema 迁移说明（第四周整改）

## 1. 题型枚举 `QuestionType`

- 新增 `SINGLE_CHOICE = "single_choice"`。
- 保留 `MULTIPLE_CHOICE = "multiple_choice"`（兼容旧数据）。
- 新数据、验证报告和入库数据统一输出 `single_choice`；旧数据读取兼容 `multiple_choice`。

## 2. `MCQuestion` 新增统一契约字段（均有默认值，向后兼容）

| 字段 | 类型 | 默认值 |
|---|---|---|
| `primary_kp_id` | str | `""` |
| `misconception_tag_id` | Optional[str] | `None` |
| `subject` | str | `""` |
| `year` | Optional[int] | `None` |
| `question_number` | Optional[int] | `None` |
| `generation_status` | str | `"candidate"` |
| `validation_status` | str | `"pending"` |
| `source_type` | str | `"ai_generated"` |
| `generation_trace` | Optional[dict] | `None` |

说明：`source`（外发字段）保留，`source_type` 为内部权威字段；种子题 `source_type=seed`。

## 3. `ValidationReport` 新增字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `warnings` | List[str] | 警告级问题（不判 invalid） |
| `fail_details` | Optional[List[dict]] | 失败明细（question_id / fail_category / similar_to / similarity / matched_pattern / option_label / reason / suggested_action） |

## 4. `ValidateQuestionRequest` 新增字段

| 字段 | 类型 | 默认值 |
|---|---|---|
| `mode` | str | `"new_generation"`（另支持 `"frozen_bank_audit"`） |

## 5. 验证模式（hard fail vs warning）

| 校验项 | frozen_bank_audit | new_generation |
|---|---|---|
| 题干/选项/答案结构 | hard fail | hard fail |
| 知识点 ID 存在 | hard fail | hard fail |
| 误解标签 ID 存在 | hard fail | hard fail |
| 标签为 draft | warning | warning |
| 语义重复 | 排除同源后判 | 排除自身后判 |
| 干扰项相关性 | warning | 试点期 warning |
| 选项语义包含/矛盾 | warning | warning |
| 选项歧义 / 答案解析一致性 / 无图风险 | warning | warning |

## 6. 兼容性

- 所有新增字段均有默认值，旧数据、旧适配器输出（不含新字段）仍可直接构造 `MCQuestion`。
- 旧测试与新测试均通过（88 项）。
