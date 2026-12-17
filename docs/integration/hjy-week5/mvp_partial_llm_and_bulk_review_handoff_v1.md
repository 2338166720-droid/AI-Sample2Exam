# MVP 部分 LLM 成功与一键审核交接说明 v1

更新时间：2026-12-17  
适用分支：`feature/mvp-wednesday`

## 1. 本次解决了什么

1. 生成接口单次数量上限从 20 放宽到 40，支持一次生成 40 道单选题，也支持一次生成最多 40 道综合题。
2. LLM 批量生成不再要求“整批全部成功”。只要有一道题通过自动验证，就保留这些有效题。
3. LLM 部分成功时，优先用预生成 LLM 缓存题补齐缺口；缓存不足时再用冻结题库补齐。
4. 综合题失败原因不再误报为“LLM 返回不是 JSON 对象”；如果是超时或连接失败，会透出真实错误。
5. 人工审核页新增“一键全部通过”，可批量通过当前批次所有 `pending_review` 题。

## 2. 接口是否变化

对外接口路径和请求体结构不变，没有破坏性契约变更。

### 2.1 生成接口

```text
POST /api/generation/request
```

变化点：

| 字段 | 原口径 | 新口径 |
|---|---:|---:|
| `count` | 1–20 | 1–40 |

返回结果新增/变化：

| 字段 | 说明 |
|---|---|
| `mode` | 完整 LLM 成功仍是 `llm_live_generation`；LLM 部分成功并补齐后是 `llm_partial_fallback` |
| `note` | 会明确显示“LLM 部分成功：有效题 x/y；已用缓存题/冻结题库补齐 z 道” |
| `items[].source` | 保留每题真实来源：`llm`、`cache` 或 `frozen` |

### 2.2 审核接口

```text
POST /api/generation/{job_id}/review
```

接口未变化。前端“一键全部通过”仍按原接口逐题提交，approve 语义与单题审核一致。

## 3. 前端使用说明

1. 强制刷新页面，确认脚本版本包含 `app.js?v=mvp-flow-v5-20261217-3`。
2. 在“AI 生成题目”页分别生成单选题和综合题。
3. 进入“04 人工审核”。
4. 点击右上角“一键全部通过”。
5. 按钮会显示“通过中 x/y”；完成后自动刷新审核状态。

注意：一键通过只处理 `pending_review` 题，不会覆盖已经 `rejected` 的题。

## 4. 本地验证步骤

```powershell
git fetch origin
git checkout feature/mvp-wednesday
git pull origin feature/mvp-wednesday
```

重启后端：

```powershell
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

运行回归：

```powershell
.venv\Scripts\python.exe -m pytest tests -q --basetemp=.pytest-handoff-tmp
```

当前回归结果：

```text
235 passed
```

## 5. 联调判断口径

| 现象 | 判断 |
|---|---|
| `mode=llm_live_generation` | LLM 全部请求成功 |
| `mode=llm_partial_fallback` | LLM 部分成功，剩余题已由缓存题或冻结题库补齐 |
| `source=llm` | 该题来自实时 LLM 生成 |
| `source=cache` | 该题来自预生成 LLM 缓存 |
| `source=frozen` | 该题来自冻结题库兜底 |
| 页面仍显示“LLM 与缓存题均不可用” | 后端未重启或该批次的旧结果仍在展示 |

## 6. 排查文件

| 文件 | 用途 |
|---|---|
| `data/runtime/mvp_generation/p5_live_generation_trace_v1.jsonl` | 查看 LLM 每题调用、耗时、成功状态和错误 |
| `data/runtime/mvp_generation/p5_live_failure_samples_v1.jsonl` | 查看失败样例 |
| `data/runtime/week2.sqlite3` | 查看生成任务、审核结果和试卷 |
| `reports/week4_mvp/llm_pipeline_runbook_v1.md` | 查看 LLM 生成排障说明 |

## 7. 本次修改文件

| 文件 | 变更 |
|---|---|
| `core/week2_models.py` | 生成数量上限改为 40 |
| `core/generation_fallback.py` | 支持 LLM 部分成功和缺口补齐 |
| `app/main.py` | 保留每题真实来源 |
| `cxj-frontend/web/index.html` | 增加一键通过按钮并刷新前端缓存版本 |
| `cxj-frontend/web/app.js` | 实现一键批量通过 |
| `reports/week4_mvp/llm_pipeline_runbook_v1.md` | 同步数量口径 |
| `tests/test_p5_generation_fallback.py` | 增加部分成功/补齐测试 |
| `tests/test_mvp_flow_v5_frontend.py` | 增加一键按钮前端契约检查 |
