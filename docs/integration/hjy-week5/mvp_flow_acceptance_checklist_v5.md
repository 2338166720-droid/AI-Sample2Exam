# Sample2Exam MVP 主链路验收清单 v5

更新时间：2026-12-16  
适用分支：`feature/mvp-wednesday`  
责任人：HJY  
配合文档：`mvp_flow_contract_v5.md`、`mvp_flow_integration_handoff_v5.md`

---

## 1. 验收口径

本轮只验收一条完整主链路：

```text
上传样例卷
→ 样卷分析
→ 选择薄弱点
→ AI 生成候选题
→ 当前批次人工审核
→ 审核通过题进入个性化题池
→ 个性化组卷
→ 导出 DOCX / JSON
```

演示数据：

```text
10 道 single_choice
6 道 approved
4 道 rejected
1 份 paper_id
DOCX / JSON 导出
```

---

## 2. 主流程验收清单

| 编号 | 验收项 | 操作方式 | 通过标准 | 负责人 |
|---|---|---|---|---|
| A-01 | 上传样例卷 | 前端上传 PDF / DOCX | 返回 `upload_id`，页面展示上传成功 | DyH、CxJ |
| A-02 | 触发样卷分析 | 前端点击“分析样例卷” | 返回 `analysis_id`，分析结果持久化 | DyH |
| A-03 | 分析结果展示 | 前端渲染分析结果 | 展示知识点、难度、题型分布和风格摘要 | CxJ |
| A-04 | 薄弱点选择 | 前端选择知识点 | 至少选择 1 个 `kp_id`，保存 `selected_kp_ids` | CxJ |
| A-05 | 生成请求 | 前端提交生成 | 返回 `job_id`，页面展示生成数量 | DyH、CxJ |
| A-06 | 当前批次查询 | 审核页读取 `job_id` | 只展示当前批次题，不展示无关队列 | DyH、CxJ |
| A-07 | 审核通过 | 审核题点击通过 | 状态变为 `approved`，持久化成功 | DyH |
| A-08 | 审核拒绝 | 审核题点击拒绝并填写原因 | 状态变为 `rejected`，原因持久化成功 | DyH |
| A-09 | rejected 题过滤 | 个性化组卷 | `rejected` 题不出现在 `selected_items` | DyH |
| A-10 | 个性化组卷 | 使用 `generation_job_id` 组卷 | 返回 `paper_id`，只包含 6 道 approved 题 | DyH |
| A-11 | 组卷预览 | 前端展示预览 | 预览题量、题干、知识点与后端结果一致 | CxJ |
| A-12 | DOCX 导出 | 使用 `paper_id` 导出 | 文件可打开，内容与预览一致 | DyH、CxJ |
| A-13 | JSON 导出 | 使用 `paper_id` 导出 | 文件可打开，内容与预览一致 | DyH、CxJ |
| A-14 | 页面刷新恢复 | 刷新浏览器 | `upload_id`、`analysis_id`、`job_id`、`paper_id` 不丢失 | CxJ |
| A-15 | 内部字段隐藏 | 检查用户页面 | 不展示来源、生成状态、校验状态、占位标记、年份筛选 | CxJ |

---

## 3. 接口验收清单

| 编号 | 接口 | 处理方式 | 通过标准 |
|---|---|---|---|
| I-01 | `POST /api/exams/upload` | 保留 | 成功返回 `upload_id` |
| I-02 | `POST /api/exams/{upload_id}/analyze` | 新增 | 成功返回 `analysis_id` |
| I-03 | `GET /api/exams/{upload_id}/analysis` | 新增 | 刷新后能读取同一分析结果 |
| I-04 | `POST /api/generation/request` | 扩展 | 新增 `upload_id`、`analysis_id` 可选字段 |
| I-05 | `GET /api/generation/{job_id}` | 保留 | 能返回当前批次题 |
| I-06 | `POST /api/generation/{job_id}/review` | 新增 | approve / reject 能持久化 |
| I-07 | `POST /api/papers/personalized-preview` | 扩展 | `generation_job_id` 生效 |
| I-08 | `GET /api/papers/{paper_id}/export` | 保留 | DOCX / JSON 导出成功 |

---

## 4. 数据规则验收清单

| 编号 | 规则 | 通过标准 |
|---|---|---|
| D-01 | ID 链路 | `upload_id → analysis_id → job_id → question_id → paper_id` 可追溯 |
| D-02 | 题型 | 全部为 `single_choice` |
| D-03 | 审核状态 | 只允许 `approved` / `rejected` |
| D-04 | rejected 题 | 不进入组卷 |
| D-05 | placeholder 题 | 不进入审核、组卷、导出 |
| D-06 | 知识点 | `kp_id` 能命中现有知识点库 |
| D-07 | 导出一致性 | DOCX / JSON 与预览内容一致 |

---

## 5. Mock 数据验收清单

| 编号 | 文件 | 通过标准 |
|---|---|---|
| M-01 | `upload_success.json` | 字段与契约一致 |
| M-02 | `sample_analysis_success.json` | 包含 `analysis_id` 和 `kp_candidates` |
| M-03 | `generation_request_success.json` | 包含 `job_id` |
| M-04 | `generation_batch_questions.json` | 包含 10 道 `single_choice` |
| M-05 | `review_decisions.json` | 包含 6 approved、4 rejected |
| M-06 | `personalized_preview_success.json` | 只包含 6 道 approved 题 |
| M-07 | `paper_export_success.json` | 包含 `paper_id` 和导出文件信息 |

---

## 6. 最终冻结标准

满足以下条件后，HJY 才冻结本轮 MVP：

1. A-01 至 A-15 全部通过。
2. I-01 至 I-08 全部通过。
3. D-01 至 D-07 全部通过。
4. M-01 至 M-07 全部通过。
5. 三方联调问题记录中没有未关闭的阻塞项。
6. 不新增综合题。
7. 不修改现有可用接口命名。
