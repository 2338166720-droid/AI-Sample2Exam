# hjy 启动前整改任务单

负责人：黄君瑶  
分支：`feature/hjy-data`  
目标：固定数据契约，复核 validator 误判样例，确认三方可联调基线。

## 1. 任务背景

HJY 是数据基线和质量口径的维护人。整改期间不能让别人随意替换题库路径，也不能把 validator 首跑结果直接当作题库质量结论。

## 2. 必做项

### P0-1：固定数据契约

统一使用：

```text
data/frozen/408/question_bank_v3/
```

正式输入：

```text
408_question_bank_v3.jsonl
408_question_bank_v3.csv
408_generation_metrics_v3.csv
```

### P0-2：确认题型口径

统一约定：

```text
single_choice = 单选题，一个正确答案
```

旧数据读取时可以兼容，但新输出必须是 `single_choice`。

### P0-3：复核失败样例

等 dyh 输出：

```text
reports/week4/week4_bank_validation_samples_v2.csv
```

至少复核 30 条。

输出：

```text
docs/integration/hjy-week4/pre_flight/validator_sample_review_v1.csv
docs/integration/hjy-week4/pre_flight/validator_sample_review_report_v1.md
```

复核表字段：

| 字段 | 说明 |
|---|---|
| `question_id` | 题目 ID |
| `fail_category` | 失败类型 |
| `validator_reason` | 验证器原因 |
| `review_result` | `false_positive` / `real_issue` / `need_more_info` |
| `review_note` | 具体原因 |
| `suggested_action` | `keep` / `fix_validator` / `fix_question` |

### P0-4：统一标签策略

标签库复核完成前：

| 情况 | 结果 |
|---|---|
| `misconception_tag_id` 不存在 | hard fail |
| `misconception_tag_id` 存在但为 `draft` | warning |
| 标签与干扰项相关性弱 | warning |

标签库复核后再切换成 hard fail。

### P0-5：输出统一基线确认书

输出：

```text
docs/integration/hjy-week4/pre_flight/unified_baseline_acceptance_v1.md
```

检查项：

| 检查项 | 结果 |
|---|---|
| 三方数据路径一致 | 通过 / 不通过 |
| `single_choice` 可用 | 通过 / 不通过 |
| `MCQuestion` 字段补齐 | 通过 / 不通过 |
| 前端展示 300 题 | 通过 / 不通过 |
| validator 误判下降 | 通过 / 不通过 |
| 30 条样例复核完成 | 通过 / 不通过 |

只有全部通过，才恢复本周 LLM 试点。

## 3. 交付物

| 文件 | 说明 |
|---|---|
| `00_启动前整改方案与分工.md` | 总方案 |
| `dyh_整改任务单.md` | 给邓誉华 |
| `cxj_整改任务单.md` | 给陈星洁 |
| `hjy_整改任务单.md` | 给自己 |
| `validator_sample_review_v1.csv` | 失败样例复核表 |
| `validator_sample_review_report_v1.md` | 复核报告 |
| `unified_baseline_acceptance_v1.md` | 统一基线确认书 |

## 4. DDL

| 时间 | 任务 |
|---|---|
| 12/09 | 发布整改方案和任务单 |
| 12/09 | 等待 dyh 输出失败样例 |
| 12/10 | 复核 30 条样例 |
| 12/10 | 与 dyh、cxj 确认基线 |
| 12/10 | 输出统一基线确认书 |
