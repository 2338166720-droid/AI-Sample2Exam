# AI-Sample2Exam

AI-Sample2Exam 是一个基于样卷驱动的 408 智能出题演示系统。当前 MVP 已打通主流程：

```text
上传样卷
  → 样卷分析
  → 选择薄弱知识点 / 输入自定义知识点
  → AI 生成单选题与综合题
  → 人工审核
  → 个性化组卷
  → 导出 DOCX / JSON
```

系统内部维护冻结题库、知识点表、误解标签、RAG 索引和生成缓存。用户主流程不直接浏览内部题库；题库主要用于 RAG 参考、LLM 生成兜底、质量校验和组卷补充。

## 环境要求

- Windows / macOS / Linux 均可运行，推荐使用 Python 3.11。
- 如需调用 LLM，需要准备一个 OpenAI 兼容 API 的 API Key 和 Base URL。
- 前端为后端直接托管的静态页面，不需要单独执行 `npm install`。

## 快速开始

### 1. 克隆仓库

```bash
git clone https://github.com/2338166720-droid/AI-Sample2Exam.git
cd AI-Sample2Exam
git checkout feature/mvp-wednesday
```

如果该分支已合并到 `main`，也可以直接使用：

```bash
git checkout main
```

### 2. 创建虚拟环境并安装依赖

PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

macOS / Linux：

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
```

### 3. 创建本地配置

项目启动需要两个本地配置文件：

| 文件 | 是否提交 | 作用 |
|---|---:|---|
| `config/config.yaml` | 否 | 配置模型名、超时、重试和默认参数 |
| `.env` | 否 | 配置 API 密钥和 API Base URL |

先复制示例文件：

PowerShell：

```powershell
Copy-Item config\config.example.yaml config\config.yaml
Copy-Item .env.example .env
```

macOS / Linux：

```bash
cp config/config.example.yaml config/config.yaml
cp .env.example .env
```

然后编辑 `.env`，填入自己的密钥：

```dotenv
OPENAI_API_KEY=your-api-key
OPENAI_BASE_URL=https://your-openai-compatible-endpoint/v1
```

再编辑 `config/config.yaml`，确认模型名：

```yaml
llm:
  default_model: your-model-name
  base_url: https://your-openai-compatible-endpoint/v1
  api_key: ""
  timeout: 120
  max_retry: 2
  temperature: 0.7
```

推荐将密钥只写在 `.env` 中，`config/config.yaml` 的 `api_key` 保持为空。`.env` 与 `config/config.yaml` 都已被 `.gitignore` 忽略，不要手动强制提交。

### 4. 启动后端和前端

PowerShell：

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

macOS / Linux：

```bash
./.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

打开页面：

```text
http://127.0.0.1:8000/app/
```

打开接口文档：

```text
http://127.0.0.1:8000/docs
```

### 5. 演示模式

真实流程直接访问：

```text
http://127.0.0.1:8000/app/
```

如果只想检查页面流程，不调用真实 LLM，可访问：

```text
http://127.0.0.1:8000/app/?mockFlow=1#upload
```

如果没有配置 API Key，系统不会中断启动；LLM 相关步骤会进入失败、缓存或冻结题库兜底逻辑。完整真实生成仍需要有效的 API Key。

## 验证运行

运行离线测试：

PowerShell：

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q --basetemp=.pytest-readme-tmp
```

macOS / Linux：

```bash
./.venv/bin/python -m pytest tests -q --basetemp=.pytest-readme-tmp
```

检查 MVP 基线：

```powershell
.\.venv\Scripts\python.exe scripts\check_mvp_baseline.py
```

## 目录说明

```text
app/
  FastAPI 后端、API 路由、运行时状态和页面托管。

agent/
  样卷解析、题目生成、题目验证、难度校准和组卷 Agent。

core/
  数据模型、生成兜底、质量流水线、知识点输入解析和适配层。

cxj-frontend/web/
  前端静态页面，由 FastAPI 直接托管。

data/frozen/408/
  冻结题库、知识点、误解标签、RAG 索引数据和 MVP 缓存。

config/
  Prompt 模板和模型配置示例；真实 config.yaml 不提交。

docs/
  接口契约、验收清单、集成说明和历史交接记录。

reports/
  统计报告和指标摘要。

scripts/
  基线检查、缓存生成、题目校验和烟测脚本。

tests/
  API、前端契约、生成流程和解析回归测试。

utils/
  数据处理、LLM 客户端和构建工具。
```

## 主流程接口

MVP 使用的核心 ID 链路为：

```text
upload_id
  → analysis_id
  → job_id
  → question_id
  → paper_id
```

常用接口：

| 方法 | 路径 | 说明 |
|---|---|---|
| `POST` | `/api/exams/upload` | 上传 PDF / DOCX 样卷 |
| `POST` | `/api/exams/{upload_id}/analyze` | 分析样卷题型、难度和知识点 |
| `GET` | `/api/exams/{upload_id}/analysis` | 查询样卷分析结果 |
| `POST` | `/api/generation/request` | 创建 AI 生成任务 |
| `GET` | `/api/generation/{job_id}` | 查询生成任务结果 |
| `POST` | `/api/generation/{job_id}/review` | 提交当前批次人工审核 |
| `POST` | `/api/papers/personalized-preview` | 生成个性化组卷预览 |
| `GET` | `/api/papers/{paper_id}/export` | 导出 DOCX / JSON |

完整字段契约见：

```text
docs/integration/hjy-week5/mvp_flow_contract_v5.md
```

## 生成追踪与排障

LLM 生成相关日志和失败样例位于：

```text
data/runtime/mvp_generation/p5_live_generation_trace_v1.jsonl
data/runtime/mvp_generation/p5_live_failure_samples_v1.jsonl
```

导出文件位于：

```text
data/runtime/exports/
```

常见处理：

1. 页面显示旧版本：按 `Ctrl + F5` 强制刷新浏览器。
2. 无法真实生成：检查 `.env` 是否包含有效 `OPENAI_API_KEY`，检查 `config/config.yaml` 的 `default_model` 是否正确。
3. 导入模块失败：确认已先复制 `config/config.example.yaml` 为 `config/config.yaml`。
4. 导出失败：确认组卷预览已返回 `paper_id`。

## 分支与发布口径

当前最终 MVP 分支为：

```text
feature/mvp-wednesday
```

建议将其作为当前可复现版本合入 `main`，并发布版本标签，例如：

```text
v0.1.0-mvp
```

历史实验分支、临时交接包和本地运行数据不作为最终交付物。

## 安全注意事项

禁止提交以下文件或内容：

```text
.env
config/config.yaml
API Key
真实用户上传的试卷
本地运行日志
临时测试产物
```

提交前请检查：

```bash
git status
git diff --cached
```

确认暂存区中不包含真实密钥后再推送。
