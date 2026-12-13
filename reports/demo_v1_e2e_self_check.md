# Demo v1 全链路联调自测报告

- 生成时间：2026-12-14 01:01:20
- 运行方式：FastAPI TestClient（进程内，不另起端口）
- 隔离运行库：`C:\Projects\AI-Sample2Exam\data\runtime\week4\demo_v1_e2e.sqlite3`
- 输入：v3.3 题库可用题（排除 116 道占位题）取 10 道

> 说明：本报告由 `scripts/run_demo_v1_e2e.py` 自动生成，所有数字来自本次实际调用，不手工修改。

## 1. 接口调用记录

| 方法 | 路径 | HTTP | success | 耗时(s) | 备注 |
| --- | --- | ---: | --- | ---: | --- |
| GET | `/health` | 200 | True | 0.0397 | ok |
| GET | `/api/questions` | 200 | True | 0.0239 | ok |
| GET | `/api/questions/facets` | 200 | True | 0.0184 | ok |
| GET | `/api/blueprints` | 200 | True | 0.0124 | ok |
| POST | `/api/question/validate` | 200 | True | 0.0219 | ok |
| POST | `/api/quality/report/batch` | 200 | True | 4.8182 | 批量评估完成 10 题 |
| POST | `/api/questions/408-2024-010/review` | 200 | True | 0.0274 | 审核结果已保存 |
| POST | `/api/questions/408-2013-006/review` | 200 | True | 0.0262 | 审核结果已保存 |
| POST | `/api/questions/408-2010-012/review` | 200 | True | 0.0275 | 审核结果已保存 |
| GET | `/api/reviews/pending` | 200 | True | 0.0198 | ok |
| GET | `/api/questions/408-2024-010/review-history` | 200 | True | 0.0165 | ok |
| POST | `/api/paper/compose` | 200 | True | 0.0361 | ok |
| GET | `/api/metrics/dashboard` | 200 | True | 0.0362 | ok |
| GET | `/api/metrics/experiment` | 200 | True | 0.0355 | ok |
| GET | `/api/metrics/questions/summary` | 200 | True | 0.0139 | ok |
| GET | `/api/metrics/stage4.csv` | 200 | True | 0.0216 |  |

## 2. 质量流水线（10 题）

| 指标 | 结果 |
| --- | --- |
| 输入题量 | 10 |
| 审核状态分布 | {'valid': 10} |
| 平均综合置信度 | 0.9121 |
| 失败分类 | 无 |
| IRT 校准方法 | {'girth_2pl': 10} |
| 区分度 a 范围 | 1.3830 ~ 2.0000 |

- 批量接口总耗时：**4.8185s**，单题均摊 **0.4819s**（验证 + 校准 + 审核标记）。

## 3. 组卷结果

| 维度 | 结果 |
| --- | --- |
| paper_id | `PAPER-DEMO-V1-E2E` |
| 标题 | Demo v1 全链路自测卷 |
| 题量 | 10 |
| 总分 | 20 |
| 平均难度 | 0.54 |
| 知识点覆盖率 | 1.0 |

## 4. 指标面板快照

| 字段 | 值 |
| --- | --- |
| question_total | 300 |
| placeholder_count | 116 |
| validation_run_total | 10 |
| quality_report_total | 10 |
| quality_status_distribution | {'valid': 10} |
| mean_combined_confidence | 0.9121 |
| fail_category_distribution | {} |
| reviewed_total | 3 |
| approval_rate | 0.6667 |
| composed_paper_total | 1 |
| latest_paper | PAPER-DEMO-V1-E2E |

## 5. 验收断言

| 断言 | 结果 |
| --- | --- |
| health.success | 通过 |
| questions.total=184 | 通过 |
| facets.success | 通过 |
| blueprints.count=4 | 通过 |
| single_validate.success | 通过 |
| batch.count=10 | 通过 |
| batch.status_marked | 通过 |
| review.saved=3 | 通过 |
| review.pending.visible | 通过 |
| review.history.visible | 通过 |
| compose.success | 通过 |
| compose.schema | 通过 |
| compose.questions=valid_pool | 通过 |
| dashboard.run_total=10 | 通过 |
| dashboard.paper_total>=1 | 通过 |
| dashboard.latest_paper | 通过 |
| experiment.success | 通过 |
| summary.success | 通过 |
| stage4.csv | 通过 |
| openapi.compose | 通过 |
| openapi.quality.batch | 通过 |

- 失败项：无。

## 6. 对接材料状态

- 陈星洁《第四周前后端联调问题清单》：已找到 `AI-Sample2Exam-feature-cxj-week4/cxj-frontend/docs/week4_integration_issue_list.md`，API-01~04、FIELD-01~05、PERF-01~04 已同步到 `docs/handoff/outgoing/week4/week4_integration_issue_list.md`。
- 胡金燕 A/B 卷样例与试卷结构一致性校验标准：本轮未在 `AI-Sample2Exam-feature-hjy-data` 找到对应文件；结构一致性暂以本报告第 3 节 `ExamPaper` 字段核对 + 官方蓝图配额核对作为占位，待 HJY 提供后补充 A/B 卷对照项。

## 7. 复现

```bash
venv/Scripts/python.exe scripts/run_demo_v1_e2e.py
```
