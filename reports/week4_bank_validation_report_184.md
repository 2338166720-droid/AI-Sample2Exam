# 第四周全量题库验证报告

- 生成时间：2026-12-12 23:45:26
- 题库文件：`data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl`（184 题）
- 验证模式：`frozen_bank_audit`（冻结题库审计，整库作为语义查重对比池）
- 校准配置：IRT 2PL，分块 50 题，模拟学生 200 人/块，seed=42（可复现）
- 来源分布：seed 100、kg_rag_generated 84
- 题型分布：single_choice 184
- 已标记占位题：0 题（is_placeholder=true，前端默认过滤）
- 全量耗时：50.68s

> 说明：难度分布按题库 difficulty_level（1–5 映射 easy/medium/hard）统计；100 道种子题在接口/前端仍按 `unlabeled` 展示。区分度统计仅覆盖验证通过且校准成功的题目。

## 整体概览

- 题目总数：184
- 验证通过：184
- 验证通过率：100.00%
- 平均置信度：1.0

## 失败原因分布

| 失败类型 | 数量 | 占比 |
| --- | ---: | ---: |
| schema_error | 0 | 0.00% |
| answer_error | 0 | 0.00% |
| knowledge_mismatch | 0 | 0.00% |
| semantic_duplicate | 0 | 0.00% |
| option_conflict | 0 | 0.00% |
| code_run_error | 0 | 0.00% |

## 难度分布

- easy：47
- medium：96
- hard：41

## 知识点覆盖

- 覆盖知识点：90 / 110
- 覆盖率：81.82%

## 区分度分布（IRT 2PL）

- 统计范围：验证通过且校准成功 184 题（验证通过 184 题）
- 校准方法：girth_2pl
- 低区分度 a < 0.5：0 题
- 中区分度 0.5 ≤ a < 1.0：1 题
- 高区分度 a ≥ 1.0：183 题
- 难度参数 b：最小 -1.765，最大 0.470，均值 -0.385
- 预测正确率均值：0.7853


## 警告分布（warning，不判 invalid）

- 无警告（0 条）


## 已知基线提示（notice，不计入警告、不判 invalid）

- 无已知提示


## 同源批内查重（补充审计）

> `frozen_bank_audit` 会排除同源题目，验证报告的 `semantic_duplicate=0` 只代表跨来源无重复；本表按来源单独检查批内重复（字符二元组相似度阈值 0.8）。

| 来源 | 题数 | ≥0.8 重复对 | 最大相似度 |
| --- | ---: | ---: | ---: |
| kg_rag_generated | 84 | 4 | 0.911 |
| seed | 100 | 0 | 0.0 |

典型重复对：
- [kg_rag_generated] GEN-408-V3-000030 ↔ GEN-408-V3-000072（相似度 0.911）
- [kg_rag_generated] GEN-408-V3-000023 ↔ GEN-408-V3-000024（相似度 0.902）
- [kg_rag_generated] GEN-408-V3-000018 ↔ GEN-408-V3-000020（相似度 0.842）
- [kg_rag_generated] GEN-408-V3-000046 ↔ GEN-408-V3-000079（相似度 0.824）

## 典型失败样例

- 无失败样例
