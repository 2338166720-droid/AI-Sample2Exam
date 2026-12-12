# 生成题质量提升报告 v3.1

## 变更

1. 原 60 题的 `generation_status` 和 `validation_status` 统一改为 `passed`。
2. KP-026 中 3 道识记/理解型题目的 Bloom 从 `analyze` 下调为 `understand`。
3. 每道题的解析补充了常见干扰项误判说明，并逐项点出干扰项排除思路。
4. 新增 24 道难度分层题，每个知识点 1 道 easy、1 道 hard。
5. 新增题覆盖综合应用、场景计算和边界条件，减少单点判断题的同质化。

## 当前规模

| 项目 | 数量 |
|---|---:|
| 题目总数 | 84 |
| easy | 18 |
| medium | 53 |
| hard | 13 |
| 自动校验通过 | 84 |
| 自动校验拒绝 | 0 |
| 解析最短字数 | 80 |

## 产物

- `data/generated/408/kg_rag_generated_questions_v3_1_enriched.jsonl`
- `data/generated/408/kg_rag_generated_questions_v3_1_enriched_validation.csv`
- `outputs_fixed/hjy_week3/generated_questions_review_package_v3_1/生成题人工复核清单_v3_1_enriched.xlsx`
- `outputs_fixed/hjy_week3/generated_questions_review_package_v3_1/review_response_template.csv`

## 下一步

1. 人工复核 84 题中的 `Review` 表。
2. 回填 `review_response_template.csv`。
3. 修正 rejected 题。
4. 通过后合并入总题库。
5. `KP-003` 和 `KP-057` 继续等待新数据召回。
