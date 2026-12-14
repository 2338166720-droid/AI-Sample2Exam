# Week 4 MVP Current Docs

更新时间：2026-12-14  
当前分支：`feature/mvp-wednesday`  
当前状态：P0 / P1 已完成

## 当前权威文件

| 文件 | 用途 |
|---|---|
| `completion_and_refinement_task_plan_v1.md` | 本周 MVP + 后续整改总计划 |
| `mvp_baseline_decision_v1.md` | MVP 基线和口径决策 |
| `mvp_contract_hjy_to_dyh_cxj_v1.md` | 当前接口与字段契约 |
| `mvp_question_subset_v1.jsonl` | 60 道 MVP 题集 |
| `mvp_input_examples_v1.json` | 三组固定 demo 输入 |
| `mvp_data_check_report_v1.md` | MVP 题集自检报告 |
| `mvp_p2_p3_handoff_v1.md` | P2/P3 交接与任务说明 |

## 统一口径

1. 总题量：300。
2. 占位题：116。
3. 可用题：184。
4. MVP 展示题集：60。
5. `is_placeholder=true` 不进入前端、组卷、导出。

## 当前主链路

```text
/api/questions
/api/questions/facets
/api/generation/request
/api/paper/compose-preview
/api/papers/personalized-preview
/api/papers/{paper_id}/export
```

`/api/question/generate` 是旧接口，当前 MVP 不使用。

## 历史文档

以下文件只作为过程记录，不再作为当前交接依据：

1. `../pre_flight/wednesday_demo_task_plan_v1.md`
2. `../pre_flight/runnable_mvp_task_plan_v1.md`
3. `../pre_flight/wednesday_mvp_task_plan_v2.md`
4. `../pre_flight/wednesday_mvp_task_plan_v3_strict_timeline.md`

当前以 `completion_and_refinement_task_plan_v1.md` 为准。
