# cxj 交接包

版本：`feature/hjy-data` 上已通过第一步复核的最终版。  
日期：2026-12-09。

## 1. 包内文件

| 文件 | 用途 |
|---|---|
| `408_question_bank_v3.csv` | 300 题可读展示版 |
| `408_generation_metrics_v3.csv` | 指标长表 |
| `408_generation_metrics_v3_summary.json` | 指标面板优先数据源 |
| `01_前端指标统计面板维度需求_v1.md` | 面板需求 |
| `02_前端指标统计接口字段建议_v1.json` | 接口字段建议 |
| `cxj_整改任务单.md` | 本周启动前整改任务 |

## 2. 关键口径

1. 题库数据源统一使用 300 题 `question_bank_v3`。
2. 指标面板优先读取 `408_generation_metrics_v3_summary.json`。
3. 不要读取 84 题 `kg_rag_generated_questions_v3_2_frozen.jsonl` 作为面板取数口径。
4. 未标注的难度、Bloom 等维度统一显示为 `unlabeled`。

## 3. 复核状态

前端基础数据已从 `rejected` 转 `approved`；缺失的答案分布、知识点题量和解析长度指标已补齐。
