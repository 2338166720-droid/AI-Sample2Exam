# KG-RAG 重建报告 v3

生成日期：2026-12-05

## 变更

1. Prompt system 补回四条硬约束。
2. Prompt user 显式写入题型与生成数量。
3. Schema 增加 minItems=5 和 question_type const。
4. KP-068 和 KP-093 替换不合格 few-shot。
5. KP-003 和 KP-057 因精确命中题不足，标记为 blocked，不强行凑数。
6. 所有 v3 产物均为 pending_review。

## 结果

| 项目 | 数量 |
|---|---:|
| RAG v3 候选 | 38 |
| Prompt v3 包 | 14 |
| ready 知识点 | 12 |
| blocked 知识点 | 2 |
