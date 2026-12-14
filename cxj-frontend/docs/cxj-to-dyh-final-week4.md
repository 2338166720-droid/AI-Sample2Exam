# 陈星洁对第四周最终交接包的回执

- 日期：2026-12-14
- 输入包：`week4_final_2026-12-14.zip`
- 包内冻结提交：`2d5e445`
- 校验结果：`SHA256SUMS.txt` 25 / 25 通过
- 当前前端分支：`feature/cxj-week4`

## 1. 前端默认口径

- 题目列表、生成题库和组卷候选池默认 `184` 道；
- `is_placeholder=true` 的 116 道题默认过滤；
- 只有显式 `include_fallback=true` 才展示 300 题接口基线；
- 回填验收副本不会替换当前冻结基线，是否回填及是否取消占位标记等待 HJY 授权。

## 2. 组卷接口

`POST /api/paper/compose` 已补齐：

- 请求支持可选 `seed`；
- 请求支持可选 `paper_id`；
- `data` 严格返回 `ExamPaper`；
- 占位题不参与选题；
- 固定 `seed` 和相同题目池时结果可复现；
- 题目池不足时返回实际题量，不伪造题目。

## 3. 试卷页扩展字段确认

当前交互式试卷页继续使用 `/api/paper/compose-preview`，需要以下扩展字段：

| 字段 | 是否需要 | 用途 |
|---|---|---|
| `constraint_report` | 需要 | 展示题量、总分、学科、题型、难度和覆盖约束 |
| `irt_difficulty_distribution` | 需要 | 展示实际校准后的难度分布 |
| `selected_items` | 需要 | 展示已选题目和进入详情 |
| `question_count_requested/actual` | 需要 | 展示选题缺口 |
| `total_score_requested/actual` | 需要 | 展示得分约束是否满足 |
| `score_per_question` | 暂不需要 | 当前页面按整卷总分和题型分值展示，暂不逐题显示分值 |

上述扩展字段保留在 `compose-preview`，不加入严格 `ExamPaper` 响应。

## 4. Dashboard 字段

指标页已重新接入 `GET /api/metrics/dashboard`，并渲染：

- `quality_report_total`
- `quality_status_distribution`
- `mean_combined_confidence`
- `fail_category_distribution`
- `composed_paper_total`
- `latest_paper`

同时继续展示 300 / 184 双口径、`Warning 0 / Notice 100` 和两套知识点覆盖。

## 5. 验证

```text
week4_final_2026-12-14.zip SHA256SUMS: 25 passed, 0 failed
pytest 组卷与 API 回归: passed
node --check cxj-frontend/web/app.js: passed
```
