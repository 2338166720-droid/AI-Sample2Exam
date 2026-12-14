# 前端 v3.3 统一基线自检

- 检查日期：2026-12-13
- 数据分支：`feature/hjy-data`
- 冻结提交：`315327a`
- 交接提交：`7e9adc7`
- 前端分支：`feature/cxj-week4`
- 对接依据：DyH `week4.zip / dyh_to_cxj_handoff_v3.md`

## 1. 基线审计

执行：

```powershell
python utils/hjy-week4/audit_baseline.py
```

结果：

```text
audit_passed=True
```

## 2. 数据口径

| 项目 | 结果 |
|---|---:|
| 接口/统计基线 | 300 |
| 默认可用题 | 184 |
| 占位题 | 116 |
| 种子题 | 100 |
| KG-RAG 生成题 | 84 |
| 300 题知识点覆盖 | 110 / 110 |
| 184 题知识点覆盖 | 90 / 110 |

分布：

- 难度：easy 87 / medium 135 / hard 78
- Bloom：remember 4 / understand 90 / apply 166 / analyze 40
- 答案：A 148 / B 68 / C 50 / D 34
- Warning：0
- Notice：100（draft 标签提示，不计失败率）

## 3. 过滤检查

- 默认列表：184 题；
- `include_fallback=true`：300 题；
- `source_type=kg_rag_deterministic_fallback`：116 题；
- `is_placeholder=true`：116 题；
- 生成和组卷默认排除占位题；
- 指标面板同时展示 300 题接口基线和 184 题可用口径；
- 184 题覆盖由 `/api/generated-questions` 实际返回结果计算，不把 300 题的 110 / 110 当作可用覆盖。

## 4. 字段检查

- 100 道种子题均已补齐 `difficulty_level` 和 `bloom_level`；
- 300 题 `question_type` 统一为 `single_choice`；
- 前端把 `single_choice` 显示为“单选题”；
- 按 DyH v3 交接要求，种子题在前端暂按 `unlabeled` 展示，等待 HJY 最终确认后再启用标签；
- 质量流水线使用 `valid / pending_review / invalid`；题库数据层继续使用 `passed / pending`；
- 正式页面不读取旧 846 题文件；
- 正式运行不依赖预生成兼容 JSON。

## 5. 接口兼容

- 指标页使用 `GET /api/metrics/questions/summary`、`GET /api/metrics/experiment` 与最终版 `GET /api/metrics/dashboard`；
- Dashboard 已渲染 `quality_report_total`、`quality_status_distribution`、`mean_combined_confidence`、`fail_category_distribution`、`composed_paper_total` 和 `latest_paper`；
- 184 题数量和知识点覆盖通过 `GET /api/generated-questions` 分页读取后计算；
- “导出阶段实验表”改为前端基于上述接口生成 CSV，不再依赖 `GET /api/metrics/stage4.csv`；
- 所有请求继续携带 `X-Request-ID`；网络失败和服务端失败均展示 `request_id`。

## 6. 验证

- 合并 DyH `9715d67` 后全仓库测试：166 项通过；
- 本轮指标、API 和稳定性测试：42 项通过；
- 前端 JavaScript `node --check` 通过；
- API 冒烟结果：300 题基线、184 题可用、Warning 0、Notice 100、可用覆盖 90 / 110；
- 主要报告：
  - `reports/week4/frontend_filter_check_v1.md`
  - `cxj-frontend/docs/frontend_data_source_check.md`
  - `cxj-frontend/docs/frontend_checklist_v2.md`

## 7. 可选补充批次

`week4——v2.zip` 中的 5 道缺口知识点补充题已独立核验，覆盖 KP-100 / 101 / 102 / 109 / 110，全部为占位题。该批次未混入 116 道主批次，也未进入冻结题库和当前 184 题展示；是否纳入由 HJY 决定。

详细证据：`reports/week4/cxj_optional_gap_kp_supplement_check_v1.md`。

