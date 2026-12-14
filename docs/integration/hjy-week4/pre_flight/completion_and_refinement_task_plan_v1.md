# Completion and Refinement Task Plan v1

更新时间：2026-12-14  
总体目标：  
1. 2026-12-16 周三 14:30 前完成可运行 MVP。  
2. 2026-12-20 22:00 前完成后续质量整改、完整题库和项目冻结。  

本计划分两个阶段：

1. **完成阶段**：先跑通可展示 MVP。
2. **完美阶段**：在 MVP 后做质量整改、题库完善、审计和报告。

## 1. 总体时间线

```text
12/14  P0-P3   MVP 数据冻结 + LLM smoke test + 前端静态联调 + 缓存题预生成
12/15  P4-P8   最终冻结数据 + 真实接口接入 + E2E 联调 + MVP 冻结
12/16  P9      周三演练与演示
12/17  P10     题目/标签/Prompt 修复
12/18  P11     答案分布、mapping、重生成题修复
12/19  P12     全量验证与审计
12/20  P13     完整题库、报告、最终冻结
```

最终冻结 DDL：**2026-12-20 22:00**

## 2. 完成阶段：MVP

### P0 基准确认

DDL：2026-12-14 16:00  
负责人：HJY

1. 确认集成分支。
2. 确认 MVP 只使用 184 道可用题。
3. 确认 `is_placeholder=true` 不进入前端。
4. 确认接口契约位置。

交付：

```text
docs/integration/hjy-week4/mvp/mvp_baseline_decision_v1.md
```

### P1 数据与契约冻结

DDL：2026-12-14 18:00  
负责人：HJY

1. 从 184 道可用题中筛出 40–60 道 MVP 题。
2. 输出统一字段契约。
3. 输出 3 组固定 demo 输入。

交付：

```text
docs/integration/hjy-week4/mvp/mvp_question_subset_v1.jsonl
docs/integration/hjy-week4/mvp/mvp_input_examples_v1.json
docs/integration/hjy-week4/mvp/mvp_contract_hjy_to_dyh_cxj_v1.md
docs/integration/hjy-week4/mvp/mvp_data_check_report_v1.md
```

### P2.1 DyH LLM smoke test

DDL：2026-12-14 20:00  
负责人：DyH

1. 测单题耗时。
2. 测超时率、失败率。
3. 确认并发 2–4。

交付：

```text
reports/week4_mvp/llm_smoke_test_v1.md
reports/week4_mvp/llm_latency_sample_v1.csv
```

### P2.2 CxJ 前端静态联调

DDL：2026-12-14 22:00  
负责人：CxJ

1. 前端读取 MVP 题集。
2. 完成题目列表、详情、筛选。
3. 完成空数据兜底。

交付：

```text
docs/integration/hjy-week4/mvp/frontend_static_check_v1.md
```

### P3 LLM 缓存题预生成

DDL：2026-12-14 23:00  
负责人：DyH

1. 预生成 10–20 道 MVP 题。
2. 结果落盘。
3. 输出 trace。

交付：

```text
data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl
data/frozen/408/mvp/demo_llm_generation_trace_v1.jsonl
reports/week4_mvp/llm_failure_samples_v1.jsonl
```

### P4 HJY 最终冻结数据

DDL：2026-12-15 12:00  
负责人：HJY

1. 根据 CxJ 和 DyH 反馈修复字段 blocker。
2. 最终确认 MVP 题集。

交付：

```text
docs/integration/hjy-week4/mvp/mvp_data_frozen_v1.md
```

### P5 DyH 接管生成接口

DDL：2026-12-15 18:00  
负责人：DyH

1. 将 `/api/generation/request` 接成真实链路。
2. 链路顺序：

```text
LLM 实时生成 → LLM 缓存题 → 冻结题库题
```

3. 输出接口对接说明。

交付：

```text
docs/integration/hjy-week4/mvp/mvp_llm_handoff_dyh_to_cxj_v1.md
reports/week4_mvp/llm_pipeline_runbook_v1.md
```

### P6 CxJ 接入真实链路

DDL：2026-12-15 20:00  
负责人：CxJ

1. 前端接入真实生成接口。
2. 前端接入组卷接口。
3. 前端接入导出 JSON / DOCX。
4. 完成异常兜底。

交付：

```text
docs/integration/hjy-week4/mvp/mvp_frontend_handoff_cxj_to_team_v1.md
docs/integration/hjy-week4/mvp/frontend_mvp_checklist_v1.md
```

### P7 三人 E2E 联调

DDL：2026-12-15 22:30  
负责人：全员

完整跑通：

```text
选择条件 → 生成/组卷 → 展示试卷 → 导出试卷
```

交付：

```text
docs/integration/hjy-week4/mvp/mvp_integration_checklist_v1.md
```

### P8 冻结 MVP

DDL：2026-12-15 23:30  
负责人：全员

1. 修复所有 P0 blocker。
2. 冻结数据、接口、前端、后端版本。

交付：

```text
docs/integration/hjy-week4/mvp/mvp_freeze_note_v1.md
```

### P9 周三演练与演示

DDL：2026-12-16 14:30  
负责人：全员

| 时间 | 任务 |
|---|---|
| 09:30 | 确认分支、数据、接口、页面版本 |
| 10:00 | 数据 / LLM / 前端自检 |
| 11:00 | 复查冻结包 |
| 12:00 | 完整演练 |
| 13:00 | 修复演示级问题 |
| 14:30 | 正式可演示 |

## 3. 完美阶段：质量整改与最终冻结

这一阶段在 MVP 后执行，不阻塞周三演示。

### P10 题目、标签、Prompt 修复

DDL：2026-12-17 22:00  
负责人：DyH，HJY 复核

1. 修复 15 道 needs_fix。
2. 更新 4 个 draft 标签为 reviewed。
3. 升级 Prompt v2 → Prompt v3。
4. 保证 Prompt v3 覆盖答案均衡、语义查重、选项唯一性、标签绑定、Schema。

交付：

```text
data/frozen/408/mvp/needs_fix_questions_fixed_v1.jsonl
data/frozen/408/mvp/draft_tags_updated_v1.csv
data/frozen/408/mvp/prompt_v3_v1.md
reports/week4_mvp/needs_fix_repair_report_v1.md
```

### P11 答案分布、mapping、重生成题修复

DDL：2026-12-18 22:00  
负责人：DyH，HJY 复核

1. 整改 84 道 `kg_rag_generated` 答案分布。
2. 落地官方 mapping。
3. 替换旧 ID 并保留 alias。
4. 重排后重算答案分布和 KP 覆盖。
5. 检查解析中的选项指代。

交付：

```text
data/frozen/408/mvp/kg_rag_answer_rebalance_v1.jsonl
data/frozen/408/mvp/placeholder_replacement_mapping_v2.csv
reports/week4_mvp/mapping_landing_report_v1.md
reports/week4_mvp/answer_distribution_report_v1.md
```

### P12 全量验证与审计

DDL：2026-12-19 22:00  
负责人：DyH，HJY 验收

1. 重跑全量验证。
2. 重跑指标摘要。
3. 重跑 trace。
4. 重跑 SHA256。
5. 运行 audit 脚本。

交付：

```text
reports/week4_mvp/full_validation_report_v1.md
reports/week4_mvp/full_metrics_summary_v1.csv
reports/week4_mvp/full_trace_v1.jsonl
reports/week4_mvp/audit_result_v1.md
```

### P13 完整题库、报告与最终冻结

DDL：2026-12-20 22:00  
负责人：全员

1. 汇总最终题库。
2. 汇总知识点覆盖率、难度分布、Bloom 分布。
3. 汇总失败样例。
4. 写最终项目说明。
5. 写最终实验报告或验收材料。
6. 冻结最终版本。

交付：

```text
data/frozen/408/final/408_question_bank_final_v1.jsonl
data/frozen/408/final/408_question_bank_final_v1.csv
data/frozen/408/final/final_metrics_summary_v1.csv
reports/week4_mvp/final_project_summary_v1.md
reports/week4_mvp/final_project_freeze_note_v1.md
```

## 4. 验收标准

### MVP 验收

1. 页面能打开。
2. 至少展示 40 道题。
3. 能按知识点、Bloom、难度、题型筛选。
4. 能生成 5–10 题试卷。
5. 能导出 JSON 或 DOCX。
6. 占位题不出现。
7. LLM 失败时页面不崩。
8. E2E 没有 P0 blocker。

### 最终冻结验收

1. 当前 300 题口径完成最终审计。
2. 15 道 needs_fix 修复完成。
3. 4 个 draft 标签升级完成。
4. 84 道答案分布整改完成。
5. Prompt v3 完成。
6. mapping 落地完成。
7. 指标、trace、SHA256、audit 全部重跑通过。
8. 最终报告和冻结说明完成。

## 5. 并行说明

可以并行：

1. P2.1 DyH smoke test 与 P2.2 CxJ 静态联调。
2. P3 DyH 预生成与 CxJ 继续完善页面。
3. P10 中 Prompt 修复与题目修复可以并行。
4. P11 中答案重排与 mapping 落地可以并行。

不能并行：

1. P1 必须先于 P2.1、P2.2、P3。
2. P4 必须先于 P5、P6。
3. P5 必须先于 P6。
4. P6 必须先于 P7。
5. P7 必须先于 P8。
6. P8 必须先于 P9。
7. P9 必须先于 P10。
8. P10 必须先于 P11。
9. P11 必须先于 P12。
10. P12 必须先于 P13。

## 6. 最终 DDL

| 阶段 | 截止时间 |
|---|---|
| MVP 冻结 | 2026-12-15 23:30 |
| MVP 演示 | 2026-12-16 14:30 |
| 题目/标签/Prompt 修复 | 2026-12-17 22:00 |
| 答案分布与 mapping | 2026-12-18 22:00 |
| 全量验证与审计 | 2026-12-19 22:00 |
| 最终冻结 | 2026-12-20 22:00 |
