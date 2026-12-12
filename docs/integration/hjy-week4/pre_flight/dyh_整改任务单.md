# dyh 启动前整改任务单

负责人：邓誉华  
分支：`feature/dyh-llm`  
目标：修复 schema、验证模式和失败样例输出，让 300 题基线可以被正确评估。

## 1. 任务背景

当前 300 题数据已经冻结，但最新 validator 将约三分之二题目判为 invalid。失败集中在 `option_conflict`、`semantic_duplicate` 和 `misconception_tag`，说明验证器的适用范围和阈值需要先修正。

## 2. 必改项

### P0-1：新增 `single_choice`

修改 `core/schemas.py`：

```python
class QuestionType(str, Enum):
    SINGLE_CHOICE = single_choice
    PROGRAMMING = programming
    TRUE_FALSE = true_false
    SHORT_ANSWER = short_answer
```

旧数据读取时可以兼容 `multiple_choice`，但新数据、验证报告和入库数据必须输出 `single_choice`。

### P0-2：补齐 `MCQuestion`

新增字段：

```python
primary_kp_id: str
misconception_tag_id: Optional[str] = None
subject: str
year: Optional[int] = None
question_number: Optional[int] = None
generation_status: str = candidate
validation_status: str = pending
source_type: str = ai_generated
generation_trace: Optional[dict] = None
```

### P0-3：拆分验证模式

`agent/validate_agent.py` 需要支持：

```text
--mode frozen_bank_audit
--mode new_generation
```

建议规则：

| 校验 | 冻结题库审计 | 新生成题 |
|---|---|---|
| 题干、选项、答案结构 | hard fail | hard fail |
| 知识点 ID 存在 | hard fail | hard fail |
| 误解标签 ID 存在 | hard fail | hard fail |
| 标签为 `draft` | warning | warning |
| 语义重复 | 排除同源种子题后判 | 排除自身和同批次来源后判 |
| 干扰项相关性 | warning | 试点期 warning |

### P0-4：输出失败明细

`option_conflict` 和 `semantic_duplicate` 不能只输出类别。至少输出：

```text
question_id
fail_category
similar_to
similarity
matched_pattern
option_label
reason
suggested_action
```

## 3. 交付物

| 文件 | 说明 |
|---|---|
| `core/schemas.py` | 新增题型和字段 |
| `core/validator.py` | 修正验证规则 |
| `agent/validate_agent.py` | 支持两种验证模式 |
| `reports/week4/week4_bank_validation_report_v2.md` | 重跑汇总 |
| `reports/week4/week4_bank_validation_samples_v2.csv` | 失败样例 |
| `reports/week4/schema_migration_note.md` | schema 迁移说明 |

## 4. 验收标准

1. `single_choice` 可直接通过 schema。
2. `MCQuestion` 包含统一契约字段。
3. 重跑 300 题后不再出现约 199/300 invalid。
4. 每条失败都有具体原因。
5. `draft` 标签不再导致 hard fail。
6. HJY 抽查 30 条样例后确认误判率下降。

## 5. DDL

| 时间 | 任务 |
|---|---|
| 12/09 | 修改 schema 和验证模式 |
| 12/09 晚上 | 重跑 300 题 |
| 12/10 上午 | 输出失败样例和迁移说明 |
| 12/10 下午 | 与 HJY 确认样例 |
| 12/10 晚上 | 通过后才进入 LLM 试点 |
