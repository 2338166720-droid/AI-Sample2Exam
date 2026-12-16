# Sample2Exam MVP 主链路整改与交接文档 v5

更新时间：2026-12-16  
适用分支：`feature/mvp-wednesday`  
基准提交：`8584b8a merge: 合入P6前端真实链路与导出兜底`  
说明：本版整合并取代 v1-v4，作为本轮唯一交接依据。  
目标：不推翻已有 MVP，补齐断点，让“样例卷 → 分析 → 生成 → 审核 → 组卷 → 导出”真正串起来。

---

## 1. 现在的问题

### 1.1 主链路断点

| 编号 | 现状问题 | 造成的结果 | 主要责任侧 |
|---|---|---|---|
| P-01 | 上传样例卷后只保存文件，没有真实样卷分析 | 用户上传后无法得到知识点分布和薄弱点依据 | DyH |
| P-02 | `ParseAgent` 仍返回固定模拟蓝图 | 样卷分析结果不可信，前端无法真实展示 | DyH |
| P-03 | 分析结果没有稳定 `analysis_id` 和持久化 | 页面刷新后丢失，后续生成无法追溯 | DyH |
| P-04 | 生成页仍暴露年份筛选，且未接收样卷分析出的薄弱点 | 用户容易误解成“按年份选旧题”，无法个性化生成 | CxJ |
| P-05 | 审核页默认读取全局待审队列，而不是当前 `job_id` | 用户看不到刚生成的题，链路断在审核前 | CxJ |
| P-06 | 生成批次中的题没有专门的审核接口 | 新生成题可能不在冻结题库中，现有审核接口不稳定 | DyH |
| P-07 | 个性化组卷不能稳定读取“当前批次 approved 题” | rejected 或无关题可能混入试卷 | DyH |
| P-08 | 导出与预览的一致性没有形成强制闭环 | 可能出现预览一套、导出另一套 | DyH、CxJ |
| P-09 | 前端页面之间缺少统一状态和 ID 跳转 | 刷新、返回、跳转后链路容易断 | CxJ |
| P-10 | 内部题库、内部状态字段仍可能暴露在主流程中 | 用户误以为系统是“选旧题组卷” | CxJ |

### 1.2 必须先统一的口径

1. 主键继续使用 `upload_id`、`job_id`、`question_id`、`paper_id`，新增 `analysis_id`。
2. 不再使用“样卷分析后直接出题”这种模糊说法，必须明确：分析结果先给知识点候选，用户选择薄弱点后才生成。
3. 本轮只做 `single_choice`，综合题只预留 `question_type`。
4. `validation_status=passed` 只代表自动校验通过，不代表人工审核通过。
5. 人工审核只有 `approved` / `rejected` 两种结果，`rejected` 必须写原因。
6. `is_placeholder=true` 的题不能进入审核、组卷和导出。
7. 用户页面不展示年份、来源类型、生成状态、内部题库来源。

---

## 2. 成品预期效果

### 2.1 用户看到的流程

```text
01 上传样例卷
02 样卷分析
03 选择薄弱点
04 AI 生成题目
05 人工审核
06 组卷与导出
```

用户操作效果：

1. 上传一份 408 样例卷。
2. 系统分析样卷，展示题型、难度、知识点分布。
3. 用户从分析结果中选择薄弱知识点。
4. 系统生成 10 道单选题。
5. 用户逐题审核，通过 6 道，拒绝 4 道。
6. 系统只用 6 道 approved 题组卷。
7. 用户导出 DOCX 或 JSON，导出内容与预览一致。

### 2.2 系统内部链路

```text
upload_id
→ analysis_id
→ job_id
→ question_id
→ paper_id
```

每一层都要能追溯：

| 层级 | 说明 |
|---|---|
| `upload_id` | 一次样例卷上传 |
| `analysis_id` | 一次样卷分析结果 |
| `job_id` | 一次 AI 生成批次 |
| `question_id` | 批次内一道候选题 |
| `paper_id` | 一份由 approved 题组成的试卷 |

### 2.3 页面效果

| 页面 | 用户应看到 |
|---|---|
| 上传页 | 上传成功、文件名、`upload_id`、进入分析按钮 |
| 分析页 | 知识点分布、难度分布、题型分布、风格摘要、薄弱点选择 |
| 生成页 | 生成中/成功/失败、题量、批次 `job_id`、进入审核按钮 |
| 审核页 | 当前批次题目、题干、选项、答案、解析、通过/拒绝按钮、审核统计 |
| 组卷页 | 当前批次 approved 题量、试卷预览、`paper_id`、导出按钮 |
| 导出区 | DOCX / JSON 下载按钮、导出成功或失败提示 |

### 2.4 页面禁止展示

```text
source_type
generation_status
validation_status
is_placeholder
generation_trace
内部题库来源
年份筛选
```

---

## 3. 解决方法与任务顺序

### P0：冻结口径和接口契约

**时间：2026-12-16 23:00 前**

| 任务 | 内容 | 负责人 | 完成标志 |
|---|---|---|---|
| P0-1 | 冻结主链路 ID 和状态口径 | HJY | 三方确认 `upload_id → analysis_id → job_id → question_id → paper_id` |
| P0-2 | 冻结新增接口与扩展字段 | HJY | DyH、CxJ 明确各自要实现什么 |
| P0-3 | 冻结前端页面流程 | HJY | CxJ 确认页面改造范围 |
| P0-4 | 冻结 Mock 响应 | HJY、CxJ | 至少覆盖上传、分析、生成、审核、组卷、导出 |
| P0-5 | 冻结验收路径 | HJY | 明确 10 道题、6 approved、4 rejected |

接口口径：

| 接口 | 处理方式 | 说明 |
|---|---|---|
| `POST /api/exams/upload` | 保留 | 继续负责上传和 `upload_id` |
| `POST /api/exams/{upload_id}/analyze` | 新增 | 读取已上传文件并生成分析结果 |
| `GET /api/exams/{upload_id}/analysis` | 新增 | 刷新后恢复分析结果 |
| `POST /api/generation/request` | 扩展 | 新增可选 `upload_id`、`analysis_id` |
| `GET /api/generation/{job_id}` | 保留 | 读取当前生成批次 |
| `POST /api/generation/{job_id}/review` | 新增 | 审核当前批次题 |
| `POST /api/papers/personalized-preview` | 扩展 | 新增可选 `generation_job_id` |
| `GET /api/papers/{paper_id}/export` | 保留 | 导出 DOCX / JSON |

---

### P1：后端补齐真实链路

**时间：2026-12-17 15:00 前**

**负责人：DyH**

#### P1-1 样卷分析

新增：

```text
POST /api/exams/{upload_id}/analyze
GET  /api/exams/{upload_id}/analysis
```

实现要求：

1. 通过 `upload_id` 找到已上传文件。
2. 使用 `pdfplumber` 或 `python-docx` 提取文本。
3. 将文本交给 `ParseAgent` 分析。
4. 生成并持久化 `analysis_id`。
5. 返回题型、难度、知识点分布和风格摘要。
6. `kp_candidates` 中的 `kp_id` 必须能命中现有知识点库。
7. 解析失败时返回明确错误，不允许返回 500。

分析响应至少包含：

```json
{
  "upload_id": "upload-xxxx",
  "analysis_id": "analysis-xxxx",
  "status": "completed",
  "question_count": 10,
  "question_type_distribution": {
    "single_choice": 10
  },
  "knowledge_point_distribution": [
    {
      "kp_id": "KP-036",
      "kp_name": "进程调度",
      "question_count": 4,
      "ratio": 0.4
    }
  ],
  "difficulty_distribution": {
    "easy": 2,
    "medium": 5,
    "hard": 3
  },
  "style_summary": "该样卷偏应用与分析。",
  "kp_candidates": [
    {
      "kp_id": "KP-036",
      "kp_name": "进程调度",
      "question_count": 4,
      "ratio": 0.4
    }
  ]
}
```

#### P1-2 生成接口补充追溯字段

扩展：

```text
POST /api/generation/request
```

新增可选字段：

```text
upload_id
analysis_id
```

生成请求示例：

```json
{
  "subject": "408 计算机学科专业基础",
  "question_types": ["单选题"],
  "knowledge_points": ["KP-036", "KP-057"],
  "difficulty": "medium",
  "count": 10,
  "year_from": 2009,
  "year_to": 2025,
  "include_blind_test": false,
  "include_fallback": true,
  "seed": 2026,
  "upload_id": "upload-xxxx",
  "analysis_id": "analysis-xxxx"
}
```

响应必须继续返回：

```text
job_id
question_ids
items
selected_count
```

#### P1-3 当前批次审核

新增：

```text
POST /api/generation/{job_id}/review
```

请求示例：

```json
{
  "question_id": "GEN-408-xxxx",
  "decision": "approve",
  "reason_code": null,
  "comment": "题目清晰，答案正确。",
  "reviewer": "陈星洁"
}
```

规则：

1. `decision` 只允许 `approve` / `reject`。
2. `reject` 必须填写 `reason_code` 或 `comment`。
3. 只能审核当前 `job_id` 中的 `question_id`。
4. 审核结果必须持久化。
5. 同一题重复审核时，以最新一次为准。
6. `approved` 题进入个性化组卷候选。
7. `rejected` 题不能进入组卷。

#### P1-4 个性化组卷读取当前批次

扩展：

```text
POST /api/papers/personalized-preview
```

新增可选字段：

```text
generation_job_id
```

规则：

1. 如果传了 `generation_job_id`，只读取该批次题。
2. 只读取 `review_status=approved` 的题。
3. 过滤 `is_placeholder=true`。
4. 组卷结果持久化并返回 `paper_id`。
5. 不传 `generation_job_id` 时，保持现有行为。

#### P1-5 后端测试

至少覆盖：

1. 上传返回 `upload_id`。
2. 分析返回 `analysis_id`。
3. 生成返回 `job_id`。
4. 审核 approve / reject 正确持久化。
5. 个性化组卷只使用当前批次 approved 题。
6. `is_placeholder=true` 被过滤。
7. 导出接口根据 `paper_id` 正常返回文件。

---

### P2：前端串联页面

**时间：2026-12-17 21:00 前**

**负责人：CxJ**

#### P2-1 统一导航

主流程导航固定为：

```text
01 上传样例卷
02 样卷分析
03 AI 生成题目
04 人工审核
05 组卷与导出
```

管理类页面放到主流程之后：

```text
06 指标面板
07 教师盲评
08 内部题库
```

#### P2-2 前端状态

前端维护统一状态：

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

#### P2-3 上传页

要求：

1. 支持 PDF / DOCX。
2. 上传成功后保存 `upload_id`。
3. 显示“进入样卷分析”按钮。
4. 不显示内部存储路径。

#### P2-4 样卷分析页

要求：

1. 使用 `upload_id` 调用分析接口。
2. 展示知识点分布、难度分布、题型分布。
3. 展示 `style_summary`。
4. 用知识点名称渲染 `kp_candidates`。
5. 用户至少选择 1 个薄弱知识点。
6. 保存 `analysis_id` 和 `selected_kp_ids`。
7. 提供“进入 AI 生成”按钮。

#### P2-5 生成页

要求：

1. 接收 `selected_kp_ids`。
2. 隐藏年份输入。
3. 调用 `/api/generation/request`。
4. 保存 `job_id`。
5. 展示生成数量、通过数量、待审核数量。
6. 生成失败时显示 `note`。
7. 提供“进入人工审核”按钮。

#### P2-6 审核页

要求：

1. 使用 `job_id` 调用 `GET /api/generation/{job_id}`。
2. 只展示当前批次题。
3. 支持逐题通过、拒绝、填写理由。
4. 调用 `POST /api/generation/{job_id}/review`。
5. 实时显示 approved / rejected / pending 数量。
6. 全部审核完成后启用“进入组卷”。

#### P2-7 组卷与导出页

要求：

1. 使用 `generation_job_id` 调用个性化组卷。
2. `only_approved=true`。
3. 保存 `paper_id`。
4. 展示试卷预览。
5. 支持 DOCX 和 JSON 导出。
6. `paper_id` 缺失时禁用导出。

---

### P3：三方联调和验收

**时间：2026-12-18 17:00 前**

**负责人：HJY、DyH、CxJ**

#### P3-1 第一段：上传与分析

```text
上传样例卷
→ 获取 upload_id
→ 触发分析
→ 获取 analysis_id
→ 展示分析结果
→ 选择薄弱点
```

验收标准：

1. ID 能从前端传到后端。
2. 刷新后分析结果仍可查。
3. `kp_candidates` 可直接渲染。

#### P3-2 第二段：生成与审核

```text
选择薄弱点
→ 生成 10 道 single_choice
→ 获取 job_id
→ 审核页展示当前批次
→ 通过 6 道
→ 拒绝 4 道
```

验收标准：

1. 生成结果能进入审核页。
2. 审核状态持久化。
3. rejected 题不能进入组卷。

#### P3-3 第三段：组卷与导出

```text
使用 generation_job_id 组卷
→ 只读取 approved 题
→ 获取 paper_id
→ 导出 DOCX / JSON
```

验收标准：

1. 组卷只使用 approved 题。
2. 导出内容与预览一致。
3. `paper_id` 链路稳定。

#### P3-4 全链路验收

必须跑通：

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

任一步失败记录：

```text
失败页面或接口
失败输入
期望结果
实际结果
负责修复人
预计修复时间
```

---

## 4. 完成标准

本轮只有满足以下全部条件才算完成：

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

## 5. 交付物

### HJY

```text
mvp_flow_integration_handoff_v5.md
mvp_flow_acceptance_checklist_v5.md
tests/fixtures/mvp_flow_v5/
三方联调问题记录
MVP 冻结说明
```

### DyH

```text
样卷分析接口
样卷分析查询接口
当前批次审核接口
个性化组卷扩展
后端测试
接口联调记录
```

### CxJ

```text
统一主流程导航
样卷分析页
生成页调整
审核页当前批次化
组卷页当前批次化
导出页联调
前端自检记录
```

---

## 6. 禁止事项

1. 不重命名 `upload_id`、`job_id`、`question_id`、`paper_id`。
2. 不删除 `/api/generation/request`。
3. 不删除 `/api/papers/personalized-preview`。
4. 不把内部题库当作用户主流程。
5. 不把 `validation_status=passed` 等同于人工审核通过。
6. 不让 `is_placeholder=true` 的题进入审核、组卷或导出。
7. 不在用户页面展示年份、来源类型、生成状态。
8. 本轮不顺手实现综合题。
