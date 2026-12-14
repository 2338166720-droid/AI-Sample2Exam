# 第四周系统集成与验收说明

更新时间：2026-12-13

## 本周目标

第四周需要把已有模块整理为稳定可演示的完整链路，并产出第一批阶段实验数据。当前本地版本聚焦陈星洁负责的部分：

1. 教师可上传样例卷；
2. 教师可审核题目；
3. 教师可组卷并实际下载试卷；
4. 组织匿名整卷盲评并记录质量评分；
5. 汇总运行指标并导出阶段实验表；
6. 根据数据问题调整前端交互和组卷参数校验。

## 已完成的演示闭环

### 1. 样例卷上传

- 页面：`#upload`
- 接口：`POST /api/exams/upload`
- 支持：PDF、DOCX，单文件不超过 20 MB。
- 当前状态：文件保存和元数据记录已完成；结构化题目解析仍等待解析 Agent 接入。

### 2. 题目审核

- 页面：`#review`
- 接口：
  - `GET /api/reviews/pending`
  - `POST /api/questions/{question_id}/review`
  - `GET /api/questions/{question_id}/review-history`
- 支持通过、退回修改和拒绝；退回与拒绝必须记录原因。

### 3. 实际试卷导出

- 页面：`#compose`
- 交互式生成接口：`POST /api/paper/compose-preview`
- 严格契约接口：`POST /api/paper/compose`，支持可选 `seed` / `paper_id`，响应 `data` 严格为 `ExamPaper`
- 下载接口：

```text
GET /api/papers/{paper_id}/export?format=docx&include_answers=true&include_rubric=true
GET /api/papers/{paper_id}/export?format=json&include_answers=true
```

- Word 文件为标准 OOXML 文档，包含标题、题量、总分、建议时长、题干、选项、配图位置和可选答案解析。
- JSON 文件包含试卷参数、约束报告、完整题目和可选答案。
- 每次下载写入 `export_artifacts`，并计入指标面板与阶段实验表。
- 组卷页保留 `constraint_report`、`irt_difficulty_distribution`、实际/请求题量等预览扩展字段；这些字段不加入严格 `ExamPaper`。

### 4. 匿名整卷盲评

- 页面：`#blind`
- 接口：
  - `POST /api/reviews/blind`
  - `GET /api/reviews/blind`
  - `GET /api/reviews/blind/summary`
- 评分维度：结构相似度、题意清晰度、难度适配、题目质量、总体接受度。
- 处理建议：直接接受、修改后接受、暂不使用。
- 评阅页面不显示模型名称、自动验证分数和系统推荐结论。

### 5. 阶段实验表

- 页面按钮：`#metrics` 中的“导出阶段实验表”
- 数据接口：`GET /api/metrics/questions/summary`、`GET /api/metrics/experiment`、`GET /api/generated-questions`
- CSV 由前端基于上述稳定接口生成，不再依赖根应用未保证提供的 `/api/metrics/stage4.csv`。
- 当前包含：300 题接口基线、184 题可用口径、占位题数量、验证通过率、两套知识点覆盖、Warning、Notice 和生成请求成功率。

## 前端交互调整

- 四科比例、题型比例和难度比例在请求前检查总和；超过允许误差时直接提示，避免无意义请求。
- 组卷结果提供“Word 含答案”“Word 学生卷”和“JSON”三个实际下载入口。
- 个性化练习卷同样可以直接导出。
- 指标面板新增盲评样本数、接受度、实际导出次数。

## 本地验收步骤

1. 启动服务：

```powershell
cd C:\Users\PC\Documents\Codex\2026-11-19\new-chat\work\AI-Sample2Exam-upload
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

2. 打开 `http://127.0.0.1:8000/app/`。
3. 在“组卷与导出”生成一套试卷。
4. 下载 Word 和 JSON，检查文件可打开且题目完整。
5. 在“教师盲评”填写匿名评分并提交。
6. 在“指标面板”确认盲评和导出次数更新，下载阶段实验表。

## 当前限制

- PDF 尚未实际生成，演示时使用 Word 或 JSON。
- 样例卷解析 Agent 仍返回模拟蓝图，上传文件没有自动转成正式题目。
- 盲评需要真实教师或同学参与，代码只负责匿名记录、汇总和导出。
- 当前没有账号和角色权限，仍只适合本地演示。

