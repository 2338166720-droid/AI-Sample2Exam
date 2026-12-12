# 第四周任务顺序与 DDL

- 周期：2026-12-09 ~ 2026-12-14
- 总目标：完成三人协同整合，端到端跑通 + LLM 小批量试点 + 组卷 Demo
- 协作原则：先稳定数据接口，再接真实 LLM，再前端展示，最后冻结复盘

## 1. 总体顺序

| 阶段 | 时间 | 负责人 | 任务 | 交付物 |
|---|---|---|---|---|
| 0 | 12/09 | HJY | 冻结题库和接口说明，确认可交给另两人 | `408_question_bank_v3.jsonl`、`dyh_validation_adapter.py`、`dyh_interface_alignment.md` |
| 1 | 12/10 | dyh | 读取题库并跑验证链路 | `week4_bank_validation_report.md` |
| 1 | 12/10 | 陈星洁 | 用现有题库做前端展示 | `frontend_checklist_v1.md` |
| 2 | 12/11 | dyh | 接入真实 LLM，生成 20–50 题试点 | `llm_pilot_v1.jsonl` |
| 2 | 12/11 | HJY | 审核 LLM 试点题的数据字段、知识点和标签 | `llm_pilot_review_v1.md` |
| 2 | 12/11 | 陈星洁 | 完成指标面板展示 | `frontend_metrics_demo.md` |
| 3 | 12/12 | dyh | 输出 LLM 试点题验证报告 | `llm_pilot_validation_report_v1.md` |
| 3 | 12/12 | HJY | 根据 LLM 验证结果优化 Prompt | `prompt_v2.md` |
| 3 | 12/12 | 陈星洁 | 记录前端展示问题 | `frontend_issue_list_v1.md` |
| 4 | 12/13 | dyh | 做 BlueprintAdapter 组卷 Demo | `paper_demo_v1.json` |
| 4 | 12/13 | 陈星洁 | 展示题目与指标结果 | `frontend_e2e_demo.md` |
| 4 | 12/13 | HJY | 复核整条链路质量 | `week4_quality_check.md` |
| 5 | 12/14 | 全员 | 冻结版本并复盘 | `Week4_任务完成记录.md`、`Week4_联调交接说明.md` |

## 2. 按人拆分

### HJY（数据 / 接口 / 质量）

| DDL | 任务 | 交付物 | 工作量 |
|---|---|---|---|
| 12/09 | 冻结题库和接口说明 | `dyh_interface_alignment.md`、`dyh_validation_adapter.py` | 中 |
| 12/11 | 审核 LLM 试点题 | `llm_pilot_review_v1.md` | 中 |
| 12/12 | 优化 Prompt | `prompt_v2.md` | 中 |
| 12/13 | 质量复核整条链路 | `week4_quality_check.md` | 中 |
| 12/14 | 冻结与写周报 | `Week4_任务完成记录.md`、`Week4_联调交接说明.md` | 小 |

### dyh（智能体 / 生成 / 验证 / 组卷）

| DDL | 任务 | 交付物 | 工作量 |
|---|---|---|---|
| 12/10 | 读取题库并跑验证 | `week4_bank_validation_report.md` | 中 |
| 12/11 | 接入真实 LLM 试点 | `llm_pilot_v1.jsonl`、`llm_pilot_trace.jsonl` | 大 |
| 12/12 | 输出 LLM 试点验证报告 | `llm_pilot_validation_report_v1.md` | 中 |
| 12/13 | 完成 BlueprintAdapter 组卷 Demo | `paper_demo_v1.json` | 大 |
| 12/14 | 冻结整合版本 | `week4_final_freeze_note.md` | 小 |

### 陈星洁（前端 / 展示 / 指标）

| DDL | 任务 | 交付物 | 工作量 |
|---|---|---|---|
| 12/10 | 展示现有 300 题库 | `frontend_checklist_v1.md` | 中 |
| 12/11 | 展示指标面板 | `frontend_metrics_demo.md` | 中 |
| 12/12 | 记录前端问题 | `frontend_issue_list_v1.md` | 小 |
| 12/13 | 完成端到端展示 | `frontend_e2e_demo.md` | 中 |
| 12/14 | 配合冻结复盘 | `frontend_freeze_note.md` | 小 |

## 3. 关键依赖

```text
HJY 冻结题库
  ↓
dyh 读取题库并验证
  ↓
dyh 接入 LLM，生成试点题
  ↓
HJY 审核并优化 Prompt
  ↓
dyh 验证 LLM 试点题
  ↓
陈星洁展示题库、指标和生成结果
  ↓
dyh 完成组卷 Demo
  ↓
三人冻结并复盘
```

## 4. 优先级

1. 端到端跑通
2. 真实 LLM 小批量试点
3. 验证报告
4. 前端展示
5. 组卷 Demo
6. 复盘与冻结

## 5. 注意事项

- 本周不要重新生成全部 300 题。
- LLM 试点题先控制在 20–50 道。
- 出现阻塞时先记录在 `week4_integration_issue_list.md`，不要等全部修完再沟通。
- 12/14 只做冻结和复盘，不再新增功能。
