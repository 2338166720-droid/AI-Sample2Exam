# 陈星洁对 DyH 第四周交接 v3 的回执

- 更新时间：2026-12-13
- 对应输入：`week4——v2.zip / week4/dyh_to_cxj_handoff_v3.md`
- 前端分支：`feature/cxj-week4`

## 1. 接口处理

前端已不再依赖根应用缺失的两个路由：

- `GET /api/metrics/dashboard`
- `GET /api/metrics/stage4.csv`

指标页现使用：

- `GET /api/metrics/questions/summary`
- `GET /api/metrics/experiment`
- `GET /api/generated-questions?page=1&page_size=100&include_fallback=false`

184 道可用题数量和知识点覆盖由第三个接口按实际返回结果计算。阶段实验表由前端根据这些稳定接口生成 CSV，因此不需要 DyH 额外补旧路由。

## 2. 前端对齐结果

| 项目 | 当前结果 |
|---|---|
| 默认题目、生成题库、组卷候选池 | 184 |
| 完整接口基线 | 300 |
| 占位回退题 | 116，`is_placeholder=true` 默认过滤 |
| 300 题知识点覆盖 | 110 / 110 |
| 184 题知识点覆盖 | 90 / 110 |
| Warning / Notice | 0 / 100，分开展示，Notice 不计失败率 |
| `review_status` | `valid / pending_review / invalid` |
| 题库 `validation_status` | 保留 `passed / pending`，未全局替换 |
| 种子题难度 / Bloom | 暂显示 `unlabeled`，等待 HJY 确认 |
| Request ID | 请求头携带；服务端失败和浏览器网络失败均展示 |

## 3. 验证

```text
node --check cxj-frontend/web/app.js
166 passed（本轮相关子集 42 passed）
```

API 冒烟结果：

```text
summary_total=300
placeholder=116
warning=0
notice=100
experiment_total=300
usable_count=184
usable_coverage=90
```

## 4. 缺口知识点补充批次

已核对 v2 包中的独立补充目录：

- 题量：5 / 5；
- 覆盖：KP-100 / 101 / 102 / 109 / 110；
- 答案：A2 / B1 / C1 / D1；
- 全部 `is_placeholder=true`；
- 验证状态 valid 5/5；质量审核状态为 valid 4 / pending_review 1；
- 题号使用 `GEN-408-SUP-*`，不与 116 道 `GEN-408-PH-*` 主批次混用。

该批次不进入当前前端题库和指标口径，是否纳入由 HJY 决定。116 道 LLM 候选主批次同样尚未回填冻结基线，前端继续按 184 道展示。
