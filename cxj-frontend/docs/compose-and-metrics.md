# 第三周开发说明

周期：2026-11-30 至 2026-12-06  
负责人：陈星洁  
GitHub 分支：`feature/cxj-frontend`
基线：第二周 `feature/cxj-week2` / `week2`

## 本周目标

1. 实现约束组卷雏形：总分、题量、四科比例、题型比例、知识点覆盖和难度分布。
2. 支持按薄弱知识点权重生成个性化练习卷。
3. 实现指标统计面板：验证通过率、审核批准率、知识点覆盖率和难度分布。
4. 联通生成、人工审核、组卷、导出预留和指标统计流程。

## 已完成

### 组卷与个性化

- 组卷结果保存到 SQLite，不再只返回一次性 JSON。
- 支持从 89 套官方 Blueprint 选择后自动填充参数。
- 支持“仅使用教师已通过题目”约束。
- 支持显式题目池 ID 约束。
- 支持知识点权重加权选题：

```text
record_weight = 1 + 10 × Σ(该题知识点对应的薄弱点权重)
```

- 新增 `/api/papers/personalized-preview`，默认生成 10 题、20 分、30 分钟练习卷。
- 新增试卷列表和详情：

```text
GET /api/papers
GET /api/papers/{paper_id}
```

### IRT 难度分布

- 组卷完成后，对所选选择题调用 CalibrateAgent 批量校准。
- 使用 `IRTCalibrator.difficulty_to_level` 将 b 值映射成 easy/medium/hard。
- 组卷结果返回 `irt_difficulty_distribution` 和 `calibration_methods`。
- 综合题暂不进入选择题 IRT 校准，并在约束报告中记录跳过数量。

### 审核与验证

- 题目详情可调用验证 Agent。
- 验证结果保存到 `validation_runs`。
- 保存 Schema、答案唯一性、重复检测、知识点匹配、失败原因和置信度。
- 审核决定继续保存到 `review_records`。

### 指标面板

新增：

```text
GET /api/metrics/dashboard
```

统计内容：

- 主题库和增强种子题数量；
- 误解标签与 Blueprint 数量；
- 待审核题目数；
- 教师批准率；
- 自动验证次数与通过率；
- 质量流水线状态分布 `passed/pending_review/failed`；
- 综合置信度均值和验证失败原因分类；
- 生成任务数量；
- 已组卷数量；
- 最近一张试卷的知识点覆盖率、四科分布、题型分布和难度分布；
- 含图但缺资源的题目数量。

### 生成题库指标接口

新增：

```text
GET /api/metrics/questions/summary
```

数据来自胡金燕第三周生成的 300 题题库：

- 100 道种子题；
- 200 道 KG-RAG 生成题；
- 验证通过率 100%；
- 生成请求成功率 100%；
- 覆盖 110 个知识点；
- 按难度、学科、Bloom、答案和来源展示分布。

难度、Bloom 按固定顺序返回；未标注的 100 道种子题通过
`unclassified_counts` 单独说明，不伪造分布 key。

### 前端

- 左侧新增“07 指标面板”。
- 组卷页面新增“仅使用已通过题目”和个性化权重输入。
- 增加“生成 10 道个性化练习”按钮。
- 生成结果中的题目可直接进入人工审核。
- 审核结果与指标面板联动。

## 当前限制

- 难度元数据仍不完整，指标面板会单独显示 `uncalibrated`。
- 文件上传没有接入真实样例卷解析。
- 验证 Agent 已升级为 Schema、答案、选项冲突、知识点和语义查重多维校验。
- 导出仍为任务预留，不生成真实 PDF/DOCX。
- 个性化权重来自手工输入或测试数据，尚未接真实学生作答档案。
- 220 个图片引用已安装并能按题目访问；部分资源带水印，正式演示前需清理。

## 运行

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- 页面：`http://127.0.0.1:8000/app/`
- 指标：`http://127.0.0.1:8000/app/#metrics`
- Swagger：`http://127.0.0.1:8000/docs`
