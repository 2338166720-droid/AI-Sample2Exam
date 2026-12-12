# 116 道回退题重生成与验证报告 v1

- 生成时间：2026-12-12 21:17:54
- 生成方式：{'offline_deterministic_v2': 116}
- 输入回退题：116 道；可用题池：184 道
- 输出：`data/runtime/week4/fallback_regenerated_v1.jsonl`
- 答案位置分布：{'A': 29, 'B': 29, 'C': 29, 'D': 29}
- 批内最大相似度：0.612（阈值 0.8）
- 超阈值题目：0 道

## 1. 验证总览

- 生成题数：116
- 验证通过：116
- 通过率：100.00%
- 平均置信度：1.0

## 2. 失败原因分布

| 失败类型 | 数量 | 占比 |
| --- | ---: | ---: |
| schema_error | 0 | 0.00% |
| answer_error | 0 | 0.00% |
| knowledge_mismatch | 0 | 0.00% |
| semantic_duplicate | 0 | 0.00% |
| option_conflict | 0 | 0.00% |
| code_run_error | 0 | 0.00% |

## 3. 警告与已知提示

| 警告类型 | 条数 |
| --- | ---: |
| draft_tag | 100 |

## 4. 典型失败样例

- 无失败样例

## 5. 重要说明

1. 未配置 LLM API Key 时，本批为离线确定性候选模板，仅用于验证「答案均衡 + 批内查重 + validator」链路，不代表最终题目质量。
2. 配置 `OPENAI_API_KEY` 后使用 `--use-llm` 重新生成；生成结果仍需胡金燕复核。
3. 候选题均标记 `is_placeholder=true` / `validation_status=pending`，通过验证也不代表可直接入库展示。
4. draft 标签仍按 HJY 约定输出 warning，不判 invalid；标签复核完成后可升级为 hard fail。
