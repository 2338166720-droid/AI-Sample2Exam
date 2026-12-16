# Sample2Exam MVP 主链路 HJY 交接文档 v5

更新时间：2026-12-16  
适用分支：`feature/mvp-wednesday`  
交接人：HJY  
接收人：DyH、CxJ  
状态：P0 契约与验收资料已完成，P1/P2/P3 尚未开始  
目标：补齐当前 MVP 的主链路断点，而不是重构现有系统。

---

## 1. 当前结论

当前 MVP 已经具备以下能力：

1. 文件上传已可用。
2. 生成任务与三级兜底已可用。
3. 当前批次生成结果查询已可用。
4. 个性化组卷接口已可用。
5. DOCX / JSON 导出接口已可用。

当前主链路还缺：

1. 样例卷上传后的真实分析。
2. 分析结果的持久化和 `analysis_id`。
3. 当前生成批次的人工审核。
4. 个性化组卷按当前批次 approved 题过滤。
5. 前端主流程页面的 ID 串联。

因此本轮不是重做系统，而是只补齐这些断点。

---

## 2. HJY 已完成内容

| 交付物 | 路径 | 状态 |
|---|---|---|
| 主链路交接总文档 | `docs/integration/hjy-week5/mvp_flow_integration_handoff_v5.md` | 已完成 |
| 接口契约 | `docs/integration/hjy-week5/mvp_flow_contract_v5.md` | 已完成 |
| 成品联通效果图 | `docs/integration/hjy-week5/mvp_flow_connection_diagram_v1.md` | 已完成 |
| 验收清单 | `docs/integration/hjy-week5/mvp_flow_acceptance_checklist_v5.md` | 已完成 |
| 联调问题记录模板 | `docs/integration/hjy-week5/mvp_flow_integration_issue_log_v5.md` | 已完成 |
| Mock 数据包 | `tests/fixtures/mvp_flow_v5/` | 已完成 |

Mock 数据覆盖：

```text
上传成功
样卷分析成功 / 失败
生成成功 / 失败
10 道 single_choice
6 道 approved
4 道 rejected
个性化组卷成功
导出文件元数据
```

---

## 3. 主链路契约

所有页面和接口必须使用同一条 ID 链：

```text
upload_id
→ analysis_id
→ job_id
→ question_id
→ paper_id
```

完整接口链：

```text
POST /api/exams/upload
→ upload_id

POST /api/exams/{upload_id}/analyze
→ analysis_id + kp_candidates

GET /api/exams/{upload_id}/analysis
→ 刷新后恢复分析结果

POST /api/generation/request
→ job_id

GET /api/generation/{job_id}
→ 当前批次候选题

POST /api/generation/{job_id}/review
→ approved / rejected

POST /api/papers/personalized-preview
→ 只读取当前批次 approved 题
→ paper_id

GET /api/papers/{paper_id}/export
→ DOCX / JSON
```

---

## 4. 现有接口保护规则

本轮不重命名、不删除、不调整现有可用接口。

必须保留：

```text
POST /api/exams/upload
POST /api/generation/request
GET  /api/generation/{job_id}
POST /api/papers/personalized-preview
GET  /api/papers/{paper_id}/export
GET  /api/reviews/pending
POST /api/questions/{question_id}/review
POST /api/paper/compose-preview
POST /api/exam/parse
POST /api/question/generate
POST /api/question/validate
POST /api/paper/compose
```

本轮只新增：

```text
POST /api/exams/{upload_id}/analyze
GET  /api/exams/{upload_id}/analysis
POST /api/generation/{job_id}/review
```

本轮只向后兼容扩展：

```text
POST /api/generation/request
POST /api/papers/personalized-preview
```

扩展字段：

```text
POST /api/generation/request           新增可选 upload_id、analysis_id
POST /api/papers/personalized-preview  新增可选 generation_job_id
```

---

## 5. DyH 待办

### 5.1 样卷分析

需要实现：

```text
POST /api/exams/{upload_id}/analyze
GET  /api/exams/{upload_id}/analysis
```

要求：

1. 根据 `upload_id` 找到已上传文件。
2. 提取 PDF / DOCX 文本。
3. 复用或扩展现有 `ParseAgent`。
4. 生成并持久化 `analysis_id`。
5. 返回知识点分布、难度分布、题型分布、风格摘要、`kp_candidates`。
6. `kp_id` 必须命中现有知识点库。
7. 解析失败返回明确错误，不允许 500。

### 5.2 当前批次审核

需要实现：

```text
POST /api/generation/{job_id}/review
```

要求：

1. 只允许审核当前 `job_id` 中的 `question_id`。
2. `decision` 只允许 `approve` / `reject`。
3. `reject` 必须填写原因。
4. 审核结果持久化。
5. 同一题重复审核时，以最新一次为准。
6. `approved` 题进入个性化组卷候选。
7. `rejected` 题不进入组卷。

### 5.3 生成接口扩展

扩展：

```text
POST /api/generation/request
```

新增可选字段：

```text
upload_id
analysis_id
```

要求：

1. 不传新字段时保持现有行为。
2. 传新字段时保存追溯关系。
3. 继续返回 `job_id`。

### 5.4 个性化组卷扩展

扩展：

```text
POST /api/papers/personalized-preview
```

新增可选字段：

```text
generation_job_id
```

要求：

1. 不传 `generation_job_id` 时保持现有行为。
2. 传了 `generation_job_id` 时，只读取该批次题。
3. 只读取 `review_status=approved` 的题。
4. 过滤 `is_placeholder=true`。
5. 结果持久化并返回 `paper_id`。

### 5.5 后端测试

至少覆盖：

1. 上传返回 `upload_id`。
2. 分析返回 `analysis_id`。
3. 生成返回 `job_id`。
4. 审核 approve / reject 正确持久化。
5. 个性化组卷只使用当前批次 approved 题。
6. `is_placeholder=true` 被过滤。
7. 导出接口根据 `paper_id` 正常返回文件。

---

## 6. CxJ 待办

### 6.1 统一主流程

页面顺序固定为：

```text
01 上传样例卷
02 样卷分析
03 AI 生成题目
04 人工审核
05 组卷与导出
```

管理类页面后置：

```text
06 指标面板
07 教师盲评
08 内部题库
```

### 6.2 前端状态

维护统一状态：

```json
{
  "flow": {
    "upload_id": "",
    "analysis_id": "",
    "selected_kp_ids": [],
    "job_id": "",
    "paper_id": ""
  }
}
```

要求：

1. 刷新后不丢失。
2. 页面之间只传 ID，不传完整题目对象。
3. 下一步按钮根据 ID 是否存在启用或禁用。

### 6.3 上传页

要求：

1. 支持 PDF / DOCX。
2. 上传成功后保存 `upload_id`。
3. 显示“进入样卷分析”。
4. 不显示内部存储路径。

### 6.4 样卷分析页

要求：

1. 使用 `upload_id` 调用分析接口。
2. 展示知识点、难度、题型分布。
3. 展示 `style_summary`。
4. 用知识点名称渲染 `kp_candidates`。
5. 用户至少选择 1 个薄弱知识点。
6. 保存 `analysis_id` 和 `selected_kp_ids`。
7. 提供“进入 AI 生成”按钮。

### 6.5 生成页

要求：

1. 接收 `selected_kp_ids`。
2. 隐藏年份输入。
3. 调用 `/api/generation/request`。
4. 保存 `job_id`。
5. 展示生成数量、通过数量、待审核数量。
6. 生成失败时显示 `note`。
7. 提供“进入人工审核”按钮。

### 6.6 审核页

要求：

1. 使用 `job_id` 调用 `GET /api/generation/{job_id}`。
2. 只展示当前批次题。
3. 支持逐题通过、拒绝、填写理由。
4. 调用 `POST /api/generation/{job_id}/review`。
5. 实时显示 approved / rejected / pending 数量。
6. 全部审核完成后启用“进入组卷”。

### 6.7 组卷与导出页

要求：

1. 使用 `generation_job_id` 调用个性化组卷。
2. `only_approved=true`。
3. 保存 `paper_id`。
4. 展示试卷预览。
5. 支持 DOCX 和 JSON 导出。
6. `paper_id` 缺失时禁用导出。

---

## 7. 联调顺序

### 第一段：上传与分析

```text
上传样例卷
→ 获取 upload_id
→ 触发分析
→ 获取 analysis_id
→ 展示分析结果
→ 选择薄弱点
```

### 第二段：生成与审核

```text
选择薄弱点
→ 生成 10 道 single_choice
→ 获取 job_id
→ 审核页展示当前批次
→ 通过 6 道
→ 拒绝 4 道
```

### 第三段：组卷与导出

```text
使用 generation_job_id 组卷
→ 只读取 approved 题
→ 获取 paper_id
→ 导出 DOCX / JSON
```

### 最终验收路径

```text
1. 上传样例卷
2. 获取 upload_id
3. 触发样卷分析
4. 获取 analysis_id
5. 选择薄弱知识点
6. 生成 10 道 single_choice
7. 获取 job_id
8. 审核 10 道：6 approved，4 rejected
9. 使用 generation_job_id 个性化组卷
10. 获取 paper_id
11. 导出 DOCX / JSON
12. 导出文件内容与预览一致
```

---

## 8. 当前 Git 状态

当前以下内容还未提交：

```text
docs/integration/hjy-week5/
tests/fixtures/mvp_flow_v5/
```

本轮不需要 DyH、CxJ 改动以下已有接口：

```text
POST /api/exams/upload
POST /api/generation/request
GET  /api/generation/{job_id}
POST /api/papers/personalized-preview
GET  /api/papers/{paper_id}/export
```

DyH 只能做新增接口和可选字段扩展。

---

## 9. 完成标准

本轮完成的唯一标准是：

1. 主流程可以从上传走到导出。
2. `upload_id → analysis_id → job_id → question_id → paper_id` 全链路稳定。
3. 样卷分析不是模拟固定值。
4. 生成页不再暴露年份筛选。
5. 审核页展示的是当前 `job_id` 中的题。
6. 审核结果可以持久化。
7. 个性化组卷只使用当前批次 approved 题。
8. `rejected` 题不能进入组卷。
9. 导出文件内容与预览一致。
10. 用户页面看不到内部题库、来源类型、生成状态。
11. 10 道题演示路径全部通过。
12. 后端测试和前端自检全部通过。

---

## 10. 联系方式与责任分工

| 人员 | 责任 |
|---|---|
| HJY | 契约、Mock、验收、问题仲裁 |
| DyH | 样卷分析、批次审核、生成扩展、个性化组卷扩展、后端测试 |
| CxJ | 页面串联、状态管理、生成页、审核页、组卷导出页、前端自检 |

联调中遇到接口歧义，先看：

```text
docs/integration/hjy-week5/mvp_flow_contract_v5.md
```

联调中发现问题，记录到：

```text
docs/integration/hjy-week5/mvp_flow_integration_issue_log_v5.md
```
