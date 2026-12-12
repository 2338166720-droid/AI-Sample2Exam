# Cxj Frontend Delivery

本目录统一归档陈星洁负责的前端、接口、实验和文档，不再建立 week 子目录。

## 目录

```text
cxj-frontend/
  docs/          页面流程、接口需求、指标、评审、测试、报告和对接文档
  prototype/     第一周交互原型
  web/           当前由 FastAPI 托管的第四周前端工作台
  scripts/       图片资源校验与安装工具
  experiments/   消融实验配置与 A/B 一致性规则
  start.bat      Windows 双击启动入口
  start.ps1      检查端口并启动服务
```

共享后端代码继续保留在项目根目录：

```text
app/      FastAPI 路由、题库、检索、组卷和运行存储
core/     Schema、适配器、验证器和公共模型
agent/    五类 Agent
tests/    接口、数据和 Agent 测试
```

## 启动

双击：

```text
cxj-frontend/start.bat
```

或从项目根目录运行：

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

页面：

```text
http://127.0.0.1:8000/app/
```

## 文档索引

- `docs/requirements-and-flow.md`：页面流程与一期范围；
- `docs/experiment-metrics.csv`：实验指标；
- `docs/teacher-review-form.md`：教师盲评表；
- `docs/user-test-plan.md`：用户测试方案；
- `docs/report-outline.md`：结项报告骨架；
- `docs/backend-contract.md`：后端固定契约；
- `docs/integration-overview.md`：前后端集成概览；
- `docs/frontend-requirements.md`：组卷、列表、审核、导出和分页需求；
- `docs/interface-alignment.md`：三方接口总表；
- `docs/compose-and-metrics.md`：第三周组卷与指标实现；
- `docs/interface-changes.md`：第三周接口变化；
- `docs/e2e-validation-log.md`：第二周联调问题；
- `docs/e2e-metrics-log.md`：第三周指标联调问题。
- `docs/image-resource-report.md`：图片资源匹配与安装报告。
- `docs/quality-pipeline-integration.md`：第三周质量流水线、IRT 和指标口径对接说明。
- `docs/generation-metrics-requirements.md`：生成题库指标面板维度需求。
- `docs/generation-metrics-schema.json`：生成题库指标接口字段建议。
- `docs/week4-integration.md`：第四周集成范围、实际导出、盲评与验收步骤。
- `docs/blind-review-runbook.md`：匿名整卷盲评执行清单和评分口径。
- `docs/stage4-experiment-guide.md`：第四周阶段实验表字段与使用规则。
- `docs/stage4-experiment-results_v1.csv`：2026-12-09 阶段实验初始快照。
- `docs/frontend_checklist_v1.md`：12/10 的 300 题展示检查清单。
- `docs/frontend_metrics_demo.md`：12/11 的指标面板展示说明。
- `docs/frontend_issue_list_v1.md`：12/12 的前端问题清单。
- `docs/week4_integration_issue_list.md`：接口、字段和性能联调问题清单。
- `docs/week4-interface-lock.md`：胡金燕题库、邓誉华 `MCQuestion` 与前端字段的锁定口径。
- `docs/dyh-week4-contract.md`：邓誉华第四周质量状态、IRT 和失败分类接口。
- `docs/frontend-remediation-task.md`：胡金燕下发的正式数据库切换整改任务。
- `docs/frontend_data_source_check.md`：旧数据源到 300 题正式源的切换记录。
- `docs/frontend_checklist_v2.md`：300 题基线和字段映射整改验收清单。
- `docs/handoff-integration-week4.md`：胡金燕第四周联调交接说明。
- `docs/handoff-cxj-v3.3.md`：胡金燕 v3.3 统一基线前端交接原文。
- `docs/frontend_baseline_check_v1.md`：v3.3 数据、过滤和指标自检结果。
- `docs/frontend_e2e_demo.md`：12/13 的端到端演示脚本。
- `docs/frontend_freeze_note.md`：12/14 的前端冻结草稿。

## 当前限制

- 生成仍是“种子题 + RAG”演示，未接真实 LLM；
- 解析 Agent 尚未接上传文件；
- 试卷已支持实际导出 DOCX 和 JSON，PDF 尚未生成；
- 已支持匿名整卷盲评和阶段实验表导出，真实样本仍需组织教师或同学采集；
- 220 个引用图片已安装，SVG 使用 PNG 预览；抽查发现部分图片仍含水印，正式展示前需筛选；
- 难度元数据不足；
- 当前仅适合本地开发，无角色权限。
