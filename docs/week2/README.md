# 第二周开发说明

目标周期：2026-11-23 至 2026-11-29  
GitHub 分支：<https://github.com/2338166720-droid/AI-Sample2Exam/tree/feature/cxj-week2>  
状态：第二周集成代码、数据和文档已推送，尚未合并到 `main`。

## 已完成

- 合入胡金燕 408 冻结数据：846 题、110 个知识点、50 道 Gold v2。
- 合入第二周集成包：100 道增强种子题、110 个误解标签、89 套试卷蓝图和 100 条 RAG 语料。
- 新增冻结题库数据服务与 SQLite 运行存储。
- 新增样例卷上传、题目分页筛选、题目详情接口。
- 新增生成任务和结果查询接口。
- 新增待审核队列、审核决定和审核历史接口。
- 新增第二周组卷参数页与组卷预览接口。
- 组卷页面可选择一个官方 Blueprint，并自动填充题量、题型比例、难度、年份和知识点范围。
- 生成任务使用增强种子题、误解标签和 TF-IDF RAG 排序。
- 新增导出接口预留。
- 新增第二周前端工作台，由 FastAPI 直接托管。
- 将前端四类接口需求整理为 `frontend_contract_requirements.md`。
- 将邓誉华后端契约与胡金燕数据契约合并为 `team_interface_alignment.md`。
- 完成第一次端到端演示并记录问题：`e2e_issue_log.md`。
- 第二周分支已推送 GitHub，后续可创建 Pull Request 进入评审。
- 合入邓誉华 Agent 管线：解析、出题、验证、校准、组卷 5 类 Agent、统一基类和 BlueprintAdapter。
- 审核题目详情新增“运行自动验证”，可直接调用验证 Agent 显示错误原因和置信度。

## 交付接口

- 固定接口保持：`/api/exam/parse`、`/api/question/generate`、`/api/question/validate`、`/api/question/calibrate`、`/api/paper/compose`。
- 第二周新增：上传、题目列表、审核、生成任务、扩展组卷、Blueprint 和 RAG 检索接口。
- 完整字段和未决问题见 `team_interface_alignment.md`。

## 运行

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

页面：`http://127.0.0.1:8000/app/`  
Swagger：`http://127.0.0.1:8000/docs`

## 当前限制

- 生成接口是“增强种子题 + RAG 检索”演示，不调用 LLM。
- 文件上传只保存原文件，不执行解析。
- 固定解析、出题、验证、校准和组卷接口已接入 Agent 骨架；解析与出题仍为模拟实现，真实 LLM 和文档解析待替换。
- 增强种子题补齐 100 条难度元数据，但其中默认 medium 较多，仍需要教师或 IRT 校准。
- 图片资源目录未随冻结数据提供。
- 没有账号和角色权限，当前服务只应在本地开发环境运行。
