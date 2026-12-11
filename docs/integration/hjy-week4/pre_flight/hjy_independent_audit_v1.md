# HJY 独立数据基线审计 v1

审计日期：2026-12-11

范围：`data/frozen/408/question_bank_v3/`

> 本报告只检查当前数据基线本身，不包含邓誉华的 validator 重跑结果和陈星洁的前端展示结果。

## 审计结论

**通过**

## 检查项

| 检查项 | 结果 |
| --- | --- |
| bank_exists | 通过 |
| csv_exists | 通过 |
| compatible_exists | 通过 |
| bank_total_300 | 通过 |
| bank_unique_ids_300 | 通过 |
| csv_total_300 | 通过 |
| compatible_total_300 | 通过 |
| compatible_unique_ids_300 | 通过 |
| all_validation_passed | 通过 |
| fallback_all_placeholder | 通过 |
| fallback_placeholder_count_116 | 通过 |
| csv_placeholder_columns | 通过 |
| no_missing_required_jsonl_fields | 通过 |
| no_structural_issues | 通过 |
| no_missing_required_mc_fields | 通过 |
| compatible_single_choice | 通过 |
| summary_exists | 通过 |
| summary_baseline_version_v3_3 | 通过 |
| summary_total_matches_bank | 通过 |
| summary_available_matches_bank | 通过 |
| summary_placeholder_matches_bank | 通过 |
| summary_source_hash_matches_bank | 通过 |
| summary_difficulty_matches_bank | 通过 |
| summary_bloom_matches_bank | 通过 |
| summary_source_matches_bank | 通过 |
| summary_answer_matches_bank | 通过 |
| summary_question_type_matches_bank | 通过 |
| bank_all_single_choice | 通过 |
| bank_all_difficulty_labeled | 通过 |
| bank_all_bloom_labeled | 通过 |
| compatible_placeholder_flags_match_bank | 通过 |

## 基础指标

| 指标 | 数量 |
| --- | ---: |
| 主库总题数 | 300 |
| 主库唯一 ID | 300 |
| validation_status=passed | 300 |
| is_placeholder=true | 116 |
| CSV 总题数 | 300 |
| CSV 唯一 ID | 300 |
| 兼容库总题数 | 300 |
| 兼容库唯一 ID | 300 |

## 分布

### subject

| subject | 数量 |
| --- | ---: |
| 操作系统 | 75 |
| 数据结构 | 75 |
| 计算机组成原理 | 75 |
| 计算机网络 | 75 |

### source_type

| source_type | 数量 |
| --- | ---: |
| kg_rag_deterministic_fallback | 116 |
| kg_rag_generated | 84 |
| seed | 100 |

### question_type

| question_type | 数量 |
| --- | ---: |
| single_choice | 300 |

## 不进入本报告判定的事项

- validator 误报修复结果
- 前端 300 题展示结果
- LLM 试点是否可以开始
