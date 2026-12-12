# v3.3_unified_baseline 数据发布包

本目录只收录已冻结且通过一致性校验的数据文件，供后续联调、验证和前端展示直接读取。

## 版本

- 基线版本：`v3.3_unified_baseline`
- 总题量：300
- 可用题：184
- 占位题：116
- 种子题：100
- KG-RAG 生成题：84
- 确定性回退题：116

## 文件说明

| 文件 | 说明 |
| --- | --- |
| `408_question_bank_v3.jsonl` | 300 题权威数据源 |
| `408_question_bank_v3.csv` | 300 题人工查看版 |
| `408_question_bank_v3_dyh_mc_compatible.json` | 智能体模块兼容格式 |
| `408_generated_questions_v3.jsonl` | 200 道生成有效题快照 |
| `408_generated_candidates_v3.jsonl` | 200 道生成候选题快照 |
| `408_misconception_distractors_v3.jsonl` | 误解标签驱动的干扰项错因 |
| `kg_rag_generation_trace_v3.jsonl` | 116 道确定性回退题生成追溯 |
| `408_generation_metrics_v3.csv` | 分布统计可读版 |
| `408_generation_metrics_v3_summary.json` | 前端与联调统一指标摘要 |
| `408_generation_failure_samples_v3.jsonl` | 本轮失败样例，当前为空 |
| `408_generation_failure_summary_v3.csv` | 本轮失败原因汇总 |
| `misconception_tags_v2.csv` / `misconception_tags_v2.jsonl` | 误解标签库 v2 |
| `408_knowledge_points_final_v1_locked.csv` / `.jsonl` | 锁定知识点库 |
| `408_kg_nodes_v1.csv` / `408_kg_edges_v1.csv` | 知识图谱节点与依赖边 |
| `408_question_schema_v2_2.json` | 题目 Schema |
| `MANIFEST.csv` | 文件清单与哈希 |
| `SHA256SUMS.txt` | 校验和清单 |

## 使用规则

1. 程序读取以 `408_question_bank_v3.jsonl` 为准。
2. 人工查看使用 `408_question_bank_v3.csv`。
3. 智能体验证使用 `408_question_bank_v3_dyh_mc_compatible.json`。
4. 指标展示优先读取 `408_generation_metrics_v3_summary.json`。
5. `is_placeholder=true` 的题默认过滤，不进入演示、组卷和 LLM 检索。
