# MVP P0 基准校验报告 v1

生成方式：`venv/Scripts/python.exe scripts/check_mvp_baseline.py`

## 1. 结论

- 检查项：52
- 通过：49
- 警告：3
- 失败：0
- 总判定：PASS

## 2. 输入文件

- 冻结题库：`data/frozen/408/v3.3_unified_baseline_release/408_question_bank_v3.jsonl`
- 占位题清单：`data/frozen/408/question_bank_v3/placeholder_question_ids_v1.csv`
- MVP 60 题：`docs/integration/hjy-week4/mvp/mvp_question_subset_v1.jsonl`

## 3. 检查明细

| 分区 | 检查项 | 期望 | 实际 | 结果 | 说明 |
|---|---|---|---|---|---|
| P0 文件与契约路径 | 冻结题库文件存在 | `true` | `true` | PASS | data/frozen/408/v3.3_unified_baseline_release/408_question_bank_v3.jsonl |
| P0 文件与契约路径 | 占位题清单存在 | `true` | `true` | PASS | data/frozen/408/question_bank_v3/placeholder_question_ids_v1.csv |
| P0 文件与契约路径 | MVP 60 题文件存在 | `true` | `true` | PASS | docs/integration/hjy-week4/mvp/mvp_question_subset_v1.jsonl |
| P0 文件与契约路径 | 接口契约文件路径 | `"docs/integration/hjy-week4/mvp/mvp_contract_hjy_to_dyh_cxj_v1.md"` | `"mvp/mvp_contract_hjy_to_dyh_cxj_v1.md"` | WARN | 契约目前只在本地 mvp/ 交接目录，docs 集成路径缺失；需 HJY 发布到集成分支 |
| P0 文件与契约路径 | P0 基准确认文档路径 | `"docs/integration/hjy-week4/mvp/mvp_baseline_decision_v1.md"` | `"mvp/mvp_baseline_decision_v1.md"` | WARN | 文档目前只在本地 mvp/ 交接目录，docs 集成路径缺失；需 HJY 发布到集成分支 |
| P0 题库口径 | 总题量 | `300` | `300` | PASS |  |
| P0 题库口径 | 占位题数量 | `116` | `116` | PASS |  |
| P0 题库口径 | 可用题数量 | `184` | `184` | PASS |  |
| P0 题库口径 | 可用题来源构成 | `{"seed": 100, "kg_rag_generated": 84}` | `{"kg_rag_generated": 84, "seed": 100}` | PASS |  |
| P0 题库口径 | 占位题来源构成 | `{"kg_rag_deterministic_fallback": 116}` | `{"kg_rag_deterministic_fallback": 116}` | PASS |  |
| P0 题库口径 | 可用题 question_id 唯一 | `184` | `184` | PASS |  |
| P0 题库口径 | 可用题 validation_status=passed | `184` | `184` | PASS |  |
| P0 题库口径 | 可用题选项数为 4 | `184` | `184` | PASS |  |
| P0 题库口径 | 可用题答案为 A/B/C/D | `184` | `184` | PASS |  |
| P0 题库口径 | 可用题 question_id 非空 | `184` | `184` | PASS |  |
| P0 题库口径 | 可用题 题干 非空 | `184` | `184` | PASS |  |
| P0 题库口径 | 可用题 解析 非空 | `184` | `184` | PASS |  |
| P0 题库口径 | 可用题 primary_kp_id 非空 | `184` | `184` | PASS |  |
| P0 题库口径 | 可用题 primary_kp_name 非空 | `184` | `184` | PASS |  |
| P0 题库口径 | 可用题 difficulty_level 非空 | `184` | `184` | PASS |  |
| P0 题库口径 | 可用题 bloom_level 非空 | `184` | `184` | PASS |  |
| P1 MVP 60 题契约 | MVP 题量 | `60` | `60` | PASS |  |
| P1 MVP 60 题契约 | MVP question_id 唯一 | `60` | `60` | PASS |  |
| P1 MVP 60 题契约 | MVP 学科分布 | `{"数据结构": 15, "计算机组成原理": 15, "操作系统": 15, "计算机网络": 15}` | `{"操作系统": 15, "数据结构": 15, "计算机组成原理": 15, "计算机网络": 15}` | PASS |  |
| P1 MVP 60 题契约 | MVP 难度分布 | `{"easy": 16, "medium": 32, "hard": 12}` | `{"easy": 16, "hard": 12, "medium": 32}` | PASS |  |
| P1 MVP 60 题契约 | MVP Bloom 分布 | `{"remember": 2, "understand": 23, "apply": 25, "analyze": 10}` | `{"analyze": 10, "apply": 25, "remember": 2, "understand": 23}` | PASS |  |
| P1 MVP 60 题契约 | MVP 来源分布 | `{"seed": 51, "kg_rag_generated": 9}` | `{"kg_rag_generated": 9, "seed": 51}` | PASS |  |
| P1 MVP 60 题契约 | MVP 占位题数量 | `0` | `0` | PASS |  |
| P1 MVP 60 题契约 | MVP validation_status=passed | `60` | `60` | PASS |  |
| P1 MVP 60 题契约 | MVP source_type 仅 seed/kg_rag_generated | `60` | `60` | PASS |  |
| P1 MVP 60 题契约 | MVP options 为四元素数组 | `60` | `60` | PASS |  |
| P1 MVP 60 题契约 | MVP 答案为 A/B/C/D | `60` | `60` | PASS |  |
| P1 MVP 60 题契约 | MVP id == question_id | `60` | `60` | PASS |  |
| P1 MVP 60 题契约 | MVP stem_text == stem | `60` | `60` | PASS |  |
| P1 MVP 60 题契约 | MVP explanation_text == analysis | `60` | `60` | PASS |  |
| P1 MVP 60 题契约 | MVP stem_text 非空 | `60` | `60` | PASS |  |
| P1 MVP 60 题契约 | MVP explanation_text 非空 | `60` | `60` | PASS |  |
| P1 MVP 60 题契约 | MVP primary_kp_id 非空 | `60` | `60` | PASS |  |
| P1 MVP 60 题契约 | MVP primary_kp_name 非空 | `60` | `60` | PASS |  |
| P1 MVP 60 题契约 | MVP difficulty_level 非空 | `60` | `60` | PASS |  |
| P1 MVP 60 题契约 | MVP bloom_level 非空 | `60` | `60` | PASS |  |
| P1 MVP 60 题契约 | MVP 题目全部来自可用题库 | `60` | `60` | PASS |  |
| P1 MVP 60 题契约 | MVP 题目均不在占位清单 | `0` | `0` | PASS |  |
| 运行时过滤行为 | 默认列表可用题数 | `184` | `184` | PASS |  |
| 运行时过滤行为 | mvp_only=true 题数 | `60` | `60` | PASS |  |
| 运行时过滤行为 | 显式占位题审计数 | `116` | `116` | PASS |  |
| 运行时过滤行为 | mvp_only 结果不含占位题 | `0` | `0` | PASS |  |
| 运行时过滤行为 | mvp_only 结果不含回退题 | `0` | `0` | PASS |  |
| 运行时过滤行为 | facets(mvp_only) 学科分布 | `{"数据结构": 15, "计算机组成原理": 15, "操作系统": 15, "计算机网络": 15}` | `{"操作系统": 15, "数据结构": 15, "计算机组成原理": 15, "计算机网络": 15}` | PASS |  |
| 运行时过滤行为 | facets(mvp_only) 难度分布 | `{"easy": 16, "medium": 32, "hard": 12}` | `{"easy": 16, "hard": 12, "medium": 32}` | PASS |  |
| 运行时过滤行为 | facets(mvp_only) Bloom 分布 | `{"remember": 2, "understand": 23, "apply": 25, "analyze": 10}` | `{"analyze": 10, "apply": 25, "remember": 2, "understand": 23}` | PASS |  |
| 集成分支对齐 | 统一集成分支工作副本 | `"可作为提交的 git 分支"` | `"本地快照（无 .git）"` | WARN | 本地 AI-Sample2Exam-feature-mvp-wednesday 是只读代码快照，不能作为 git 提交目标；远端 feature/cxj-week4 与 feature/dyh-llm 已分叉且缺少 Week4 冻结提交。 |

## 4. 说明

- 可用题中 84 道仅提供 stem 别名、84 道仅提供 analysis 别名；运行时会归一化为 stem_text/explanation_text。
- MVP 开发保留在 feature/dyh-llm，接口按统一快照与 P0/P1 契约对齐；未修改任何队友分支内容。
- 待 HJY 发布可提交的 feature/mvp-wednesday 远端分支，或确认 feature/dyh-llm 的合并路径。

## 5. 待办

- [ ] 接口契约文件路径：契约目前只在本地 mvp/ 交接目录，docs 集成路径缺失；需 HJY 发布到集成分支
- [ ] P0 基准确认文档路径：文档目前只在本地 mvp/ 交接目录，docs 集成路径缺失；需 HJY 发布到集成分支
- [ ] 统一集成分支工作副本：本地 AI-Sample2Exam-feature-mvp-wednesday 是只读代码快照，不能作为 git 提交目标；远端 feature/cxj-week4 与 feature/dyh-llm 已分叉且缺少 Week4 冻结提交。
