# Week 4 MVP Current Docs

更新时间：2026-12-15  
当前分支：`feature/dyh-mvp-wednesday`（集成基线 `feature/mvp-wednesday @ 8584b8a`）  
当前状态：P0 / P1 / P2.1 / P3 / P4 / P5 已完成，P6 已接入，P7 第一轮 E2E 完成（DyH 后端范围通过；前端 P7-02 / P7-03 待 CxJ 修复，修复复验后进入 P8 冻结）

## 当前权威文件

| 文件 | 用途 |
|---|---|
| `mvp_data_frozen_v1.md` | P4 最终数据与字段冻结说明 |
| `mvp_contract_hjy_to_dyh_cxj_v1.md` | P4 接口与字段契约 |
| `mvp_question_subset_v1.jsonl` | 60 道 MVP 核心题集 |
| `mvp_input_examples_v1.json` | 三组固定 demo 输入 |
| `mvp_data_check_report_v1.md` | MVP 题集自检报告 |
| `frontend_static_check_v1.md` | P2.2 前端静态联调记录 |
| `mvp_p2_p3_handoff_v1.md` | P2 / P3 阶段交接背景 |
| `p4_alignment_dyh_v1.md` | P4 交接包初步对齐记录 |
| `p6_alignment_dyh_v1.md` | P6 前端交接包初步对齐记录 |
| `mvp_integration_checklist_v1.md` | P7 三人 E2E 联调检查清单（P0/P1/P2 汇总） |
| `mvp_baseline_decision_v1.md` | MVP 基线和口径决策 |

## 统一口径

1. 总题量：300。
2. 占位题：116。
3. 可用题：184。
4. MVP 展示题集：60。
5. live 缓存题：15，独立于 60 道核心题集，仅在生成链路结果中出现。
6. `is_placeholder=true` 不进入前端、组卷、导出。
7. P5 主接口固定为 `POST /api/generation/request`，不使用 `/api/question/generate`。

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
