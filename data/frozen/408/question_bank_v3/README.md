# 408 题库 v3 使用说明

当前统一基线版本：`v3.3_unified_baseline`。

## 文件结构
- `408_question_bank_v3.jsonl`：最终 300 道题库。
- `408_question_bank_v3_dyh_mc_compatible.json`：最终题库的智能体板块 `MCQuestion` 兼容版。
- `408_generated_questions_v3.jsonl`：200 道生成有效题。
- `408_misconception_distractors_v3.jsonl`：干扰项错因。
- `kg_rag_generation_trace_v3.jsonl`：生成追溯。
- `408_generation_metrics_v3.csv`：分布统计。
- `408_generation_validation_report_v3.md`：校验报告。

## 数量
- 可用题：184
- 占位题：116
- 种子题：100
- 生成题：200
- 总量：300

## 学科分布
- 数据结构：75
- 计算机组成原理：75
- 操作系统：75
- 计算机网络：75

## 使用建议
1. 程序读取使用 `408_question_bank_v3.jsonl`。
2. 交给智能体板块校验/质量报告时使用 `408_question_bank_v3_dyh_mc_compatible.json`。
3. 人工查看使用 `408_question_bank_v3.csv`。
4. 干扰项解释读取 `408_misconception_distractors_v3.jsonl`。
5. 生成追溯读取 `kg_rag_generation_trace_v3.jsonl`。
