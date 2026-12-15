# DyH 对 CxJ P6 交接包的初步对齐记录 v1

更新时间：2026-12-15  
负责人：DyH（邓誉华）  
来源交接包：`cxj_mvp_p6_handoff_20261215/`（P6 提交 `0517f9fe`，父提交 `31719d2e`）  
当前分支：`feature/dyh-mvp-wednesday@a315b1b`  
目标：后续任务开工前，确认 P6 前端接入契约与 P5 后端保持稳定一致

## 1. P6 交接包校验

- 交接包包含：`README_交接说明.md`、`commit_info.txt`、`P6_changes.patch`、`SHA256SUMS.txt` 和 `files/` 下 5 个 P6 变更文件。
- 使用 Python 忽略行尾差异校验 `SHA256SUMS.txt`：8 / 8 文件全部一致（`ALL_OK True`）。

| 文件 | 校验 |
|---|---|
| `commit_info.txt` | 一致 |
| `files/cxj-frontend/web/app.js` | 一致 |
| `files/cxj-frontend/web/index.html` | 一致 |
| `files/docs/integration/hjy-week4/mvp/frontend_mvp_checklist_v1.md` | 一致 |
| `files/docs/integration/hjy-week4/mvp/mvp_frontend_handoff_cxj_to_team_v1.md` | 一致 |
| `files/tests/test_p6_frontend_contract.py` | 一致 |
| `P6_changes.patch` | 一致 |
| `README_交接说明.md` | 一致 |

说明：`SHA256SUMS.txt` 文件本身为 CRLF 行尾，在 Git Bash 直接执行
`sha256sum -c SHA256SUMS.txt` 会把 `\r` 当作路径一部分而报错；内容哈希本身全部正确。
建议后续保存为 LF 行尾，便于脚本直接校验。

### 1.1 补丁适用性检查

- 仅执行只读检查 `git apply --check cxj_mvp_p6_handoff_20261215/P6_changes.patch`，未应用补丁、未修改任何队友文件。
- 结果：`cxj-frontend/web/app.js` 与 `cxj-frontend/web/index.html` 在当前 `feature/dyh-mvp-wednesday` 工作副本上存在上下文冲突，补丁不能直接应用。
- 原因：P6 补丁的父提交为 `31719d2e`，其 `cxj-frontend/web/*` 已包含集成分支上的后续前端改动；当前分支 `cxj-frontend/web/*` 仍是较早基线（最近提交 `76763f2`）。
- 结论：这是前端文件基线差异，不影响后端 P5 契约；P6 补丁应在包含 `31719d2e` 的分支/集成分支上应用，不要在 `feature/dyh-mvp-wednesday` 上直接 `git am`。

## 2. 队友 4 项 P5 稳定性要求逐项确认

| # | 要求 | 后端现状 | 结论 |
|---|---|---|---|
| 1 | 生成使用 `POST /api/generation/request` | `app/main.py` 路径未变；`data.source` 取值为 `llm / cache / frozen / null`；`items[*].options` 为数组 `[{label,text}]` | 一致 |
| 2 | 失败时提供 `data.note`、`msg` 和 `request_id` | HTTP 200、`success=false`；`data.status=failed`、`data.source=null`、`data.selected_count=0`、保留 `job_id` 与 `data.note`；`msg` 含 `request_id=...`，响应头 `X-Request-ID` 返回同一值 | 一致 |
| 3 | `/api/paper/compose-preview` 在 `success=false` 且有 `data` 时保留 `constraint_report` 等完整结果 | 硬约束冲突时 `success=false`，仍返回完整 `ComposeResult`：`constraint_report`、`irt_difficulty_distribution`、`selected_items`、请求/实际题量与总分、分布、`notes` 等 | 一致 |
| 4 | 导出只使用 `GET /api/papers/{paper_id}/export`，`POST /api/papers/export` 作为预留入口 | GET 返回实际 JSON / DOCX 文件；POST 返回 `status=reserved`，不生成文件 | 一致 |

### 2.1 `request_id` 字段位置说明

当前 `BaseResponse` 没有顶层 `request_id` 字段，也没有 `data.request_id` 字段；`request_id` 通过以下两处稳定提供：

1. 失败时 `msg` 末尾包含 `（request_id=...）`；
2. 所有响应头返回 `X-Request-ID`（与请求头传入值一致；未传时由后端生成 `api-...`）。

P6 前端 `api()` / `downloadFile()` 正是从响应头 `X-Request-ID` 读取并在错误信息中补全 `request_id`，
`tests/test_p6_frontend_contract.py` 也只校验 `data.note || payload.msg`，因此当前对接无需改后端结构。
如后续联调确实需要在 JSON 体内单独读 `data.request_id`，应作为新增字段另行确认后再加，避免无谓变更 P5 契约。

### 2.2 生成接口说明

- 生成成功时 `items[*].source` 与 `data.source` 一致，`items[*].options` 一定是数组，不返回占位题。
- 15 道 live 缓存题的难度字段本身为 `null`；若请求显式传 `difficulty`，缓存过滤条件不满足时会跳过缓存、继续降级到 `frozen`。
  因此“无密钥带 `difficulty=medium`”冒烟得到 `source=frozen`，“不带 `difficulty`”得到 `source=cache`，二者均符合 P4 数据与 P5 口径，不是接口不一致。

## 3. 离线接口冒烟结果（2026-12-15）

使用 `OPENAI_API_KEY=""`、临时运行时库通过 `TestClient` 验证：

| 场景 | 结果 |
|---|---|
| 生成成功（`count=5`） | HTTP 200，`success=true`，`data.source=frozen`，`selected_count=5`，`items[*].options` 均为 `list`，无占位题，响应头回传 `X-Request-ID` |
| 生成无可用结果 | HTTP 200，`success=false`，`data.status=failed`、`data.source=null`、`data.selected_count=0`、`data.note` 非空；`msg` 含 `request_id=p6-align-gen-fail`，响应头 `X-Request-ID=p6-align-gen-fail` |
| 正常组卷预览 | HTTP 200，`success=true`，`data` 包含 `constraint_report`、`irt_difficulty_distribution`、`selected_items`、请求/实际题量与总分、分布、`notes` 等字段 |
| 组卷硬约束冲突 | HTTP 200，`success=false`，`data` 存在；`constraint_report` 7 项、`irt_difficulty_distribution` 存在、`selected_items` 100 项、请求/实际题量均为 100 |
| JSON 导出 | `GET /api/papers/{paper_id}/export?format=json&include_answers=true` 返回 HTTP 200，`application/json` |
| 导出预留入口 | `POST /api/papers/export` 返回 `success=true`，`data.status=reserved` |

自动化回归：

```text
OPENAI_API_KEY="" venv/Scripts/python.exe -m pytest tests/test_p5_generation_fallback.py tests/test_compose_agent.py -q
15 passed
```

## 4. 后续注意项

| 对象 | 事项 |
|---|---|
| CxJ | P6 补丁请在包含 `31719d2e` 的分支/集成分支应用；当前 `feature/dyh-mvp-wednesday` 的 `cxj-frontend/web/*` 为较早基线，直接 `git am` 会冲突 |
| CxJ | 失败提示的 `request_id` 请继续从响应头 `X-Request-ID` 或 `msg` 中提取；后端 JSON 体内不单独返回 `data.request_id` |
| CxJ | 缓存匹配受 `difficulty` 等约束影响；冒烟时如带 `difficulty`，无密钥结果可能直接为 `source=frozen`，属预期降级 |
| HJY / 团队 | `README_交接说明.md` 显示 P6 PR #2 仍为 Draft，等待 P5 合入集成分支；当前 P5 提交已在 `feature/dyh-mvp-wednesday`（`84411b4`、`cfafb5c`、`97104b3`、`a315b1b`），可按计划合入 `feature/mvp-wednesday` |
| DyH | 本次初步对齐未发现需要修改后端代码的字段不一致；后续联调保持 P5 接口契约稳定，若发现问题再修正并反馈 CxJ |
