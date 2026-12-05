# KG-RAG 出题模块契约 v1

## 输入

1. 锁定知识点表：`data/frozen/408/408_knowledge_points_final_v1_locked.jsonl`
2. 误解标签库：`data/frozen/408/misconception_tags/misconception_tags_v2.jsonl`
3. 增强种子题：`data/frozen/408/seed_questions/408_seed_questions_v1_enriched.jsonl`

## 中间输出

1. KG 节点表：`data/frozen/408/kg/408_kg_nodes_v1.csv`
2. KG 依赖边表：`data/frozen/408/kg/408_kg_edges_v1.csv`
3. 检索候选：`data/generated/408/kg_rag_retrieval_candidates_v1.jsonl`
4. Prompt 包：`data/generated/408/kg_rag_prompt_packs_v1.jsonl`

## Prompt 包字段

| 字段 | 说明 |
|---|---|
| `request_id` | 本次生成请求唯一 ID |
| `subject` | 课程名 |
| `target_kp_ids` | 目标知识点 ID |
| `prerequisite_kp_ids` | 前置知识点 ID |
| `bloom_level` | 英文 Bloom 层级 |
| `question_type` | 本周固定为 `single_choice` |
| `count` | 生成数量 |
| `misconception_tag_ids` | 误解标签 ID |
| `retrieved_examples` | top3 相似种子题 |
| `prompt.system` | 系统提示词 |
| `prompt.user` | 用户提示词 |
| `expected_output_schema` | LLM 输出 JSON Schema |

## 出题模型输出

每道题必须包含：

1. `question_id`
2. `subject`
3. `question_type`
4. `stem`
5. `options`
6. `answer`
7. `analysis`
8. `primary_kp_id`
9. `primary_kp_name`
10. `bloom_level`
11. `difficulty`
12. `difficulty_level`
13. `misconception_tag_id`
14. `misconception_tag`
15. `generation_status`
16. `validation_status`
17. `source_type`
18. `request_id`

## 调用方式

邓誉华的 Agent 只需要读取 `kg_rag_prompt_packs_v1.jsonl`，把 `prompt.system` 和 `prompt.user` 传给 LLM，再按 `expected_output_schema` 解析结果。
