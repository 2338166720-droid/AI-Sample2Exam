# MVP 主链路 v5 前端自检记录

- 日期：2026-12-16
- 负责人：陈星洁
- 本地分支：`feature/cxj-mvp-flow-v5`
- 目标：按 `mvp_flow_contract_v5.md` 串联上传、分析、生成、审核、组卷和导出

## 1. 页面与导航

主流程导航固定为：

```text
01 上传样例卷
02 样卷分析
03 AI 生成题目
04 人工审核
05 组卷与导出
```

当前用户前端只保留以上 5 个页面；原指标面板、教师盲评、内部题库、生成题库管理和系统概览已从页面及导航移除。

新增样卷分析页，包含样卷编号、分析编号、题型分布、难度分布、知识点分布、
风格摘要和薄弱知识点选择。

## 2. 流程状态

前端持久化以下状态：

```json
{
  "upload_id": "",
  "analysis_id": "",
  "selected_kp_ids": [],
  "job_id": "",
  "paper_id": ""
}
```

状态保存在浏览器 `localStorage`，页面刷新后恢复。顶部显示当前流程阶段，并提供
“重置流程”按钮。

## 3. 各步骤接入

### 上传

- 继续调用 `POST /api/exams/upload`；
- 保存 `upload_id`；
- 展示上传编号和“进入样卷分析”按钮；
- 不展示内部存储路径。

### 样卷分析

- 调用 `POST /api/exams/{upload_id}/analyze`；
- 刷新时调用 `GET /api/exams/{upload_id}/analysis`；
- 展示分布、风格摘要和 `kp_candidates`；
- 至少选择 1 个薄弱知识点后保存 `selected_kp_ids`；
- 保存 `analysis_id` 后进入生成页。

### AI 生成

- 调用 `POST /api/generation/request`；
- 请求携带 `upload_id`、`analysis_id`、选中的 `knowledge_points`；
- 页面不展示年份筛选；
- 不向用户页面展示来源、生成状态、校验状态和占位标记；
- 保存 `job_id`，展示生成数量、通过数量、待审核数量和失败说明；
- 提供“进入人工审核”。

### 人工审核

- 使用 `GET /api/generation/{job_id}` 读取当前批次；
- 只展示当前批次题；
- 展示题干、选项、答案和解析；
- 调用 `POST /api/generation/{job_id}/review`；
- 拒绝时必须填写原因；
- 实时显示 approved / rejected / pending 数量；
- 全部审核且至少有 1 道 approved 后启用“进入组卷与导出”。

### 组卷与导出

- 使用当前 `job_id` 调用 `POST /api/papers/personalized-preview`；
- 传 `generation_job_id` 和 `only_approved=true`；
- 使用当前批次 approved 题组卷；
- 保存 `paper_id`；
- 刷新后仍保留 `paper_id`；
- 导出继续使用 `GET /api/papers/{paper_id}/export`；
- 页面只展示 preview 对应题目和导出按钮。

## 4. Mock 数据模式

为了让 P1 尚未实现时也能测试前端流程，新增显式 Mock 模式：

```text
http://127.0.0.1:8000/app/?mockFlow=1#upload
```

Mock 模式使用：

```text
cxj-frontend/web/mock/mvp_flow_v5/
```

覆盖：

- 上传成功；
- 样卷分析成功；
- 10 道 single_choice 生成批次；
- approve / reject 审核；
- 6 道 approved 题组卷；
- JSON 导出；
- 刷新后 ID 和审核状态恢复。

未带 `mockFlow=1` 时全部继续调用真实接口。

## 5. 验证

```text
node --check cxj-frontend/web/app.js：通过
OPENAI_API_KEY="" pytest tests -q：198 passed
```

已确认静态资源：

```text
/app/?mockFlow=1                                             200
/app/mock/mvp_flow_v5/upload_success.json                    200
/app/mock/mvp_flow_v5/sample_analysis_success.json            200
/app/mock/mvp_flow_v5/generation_batch_questions.json         200
/app/mock/mvp_flow_v5/personalized_preview_success.json       200
```

## 6. 待真实联调

DyH 的以下 P1 接口实现后，切回真实模式复验完整链路：

```text
POST /api/exams/{upload_id}/analyze
GET  /api/exams/{upload_id}/analysis
POST /api/generation/{job_id}/review
```

并确认：

```text
POST /api/generation/request
```

已持久化 `upload_id`、`analysis_id`，以及：

```text
POST /api/papers/personalized-preview
```

支持 `generation_job_id` 且只使用当前批次 approved 题。
