# v3.3 统一基线发布说明

- 发布日期：2026-12-11
- 基线版本：`v3.3_unified_baseline`
- 权威题库：`data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl`
- 权威指标：`data/frozen/408/question_bank_v3/408_generation_metrics_v3_summary.json`
- 兼容题库：`data/frozen/408/question_bank_v3/408_question_bank_v3_dyh_mc_compatible.json`

## 基线口径

| 指标 | 数量 |
| --- | ---: |
| 总题量 | 300 |
| 可用题 | 184 |
| 占位题 | 116 |
| 种子题 | 100 |
| KG-RAG 生成题 | 84 |
| 确定性回退题 | 116 |

难度分布：

| 难度 | 数量 |
| --- | ---: |
| easy | 87 |
| medium | 135 |
| hard | 78 |

Bloom 分布：

| Bloom | 数量 |
| --- | ---: |
| remember | 4 |
| understand | 90 |
| apply | 166 |
| analyze | 40 |

## 交接规则

1. 任何模块整改前，必须确认当前分支已经合入本基线。
2. 题库、CSV、兼容库、指标摘要冲突时，以 HJY 本目录文件为准。
3. `question_type` 统一为 `single_choice`。
4. `is_placeholder=true` 的题默认过滤，不进入演示和组卷。
5. 指标摘要由 `utils/hjy-week4/refresh_baseline_v3_3.py` 生成，不允许手改。
6. 合入后必须运行 `python utils/hjy-week4/audit_baseline.py`，结果必须是 `audit_passed=True`。

## 当前职责

| 角色 | 当前任务 |
| --- | --- |
| DyH | 基于本基线完成 116 道回退题重生成、答案位置均衡、批内语义查重 |
| CxJ | 基于本基线修正种子题难度 / Bloom 展示，并重跑前端过滤与指标验收 |
| HJY | 负责基线冻结、冲突仲裁和三方验收回填 |
