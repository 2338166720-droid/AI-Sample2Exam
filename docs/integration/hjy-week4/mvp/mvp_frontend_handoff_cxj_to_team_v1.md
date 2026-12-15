# 第五周 MVP P6 前端接入交接（CxJ → 团队）

- 日期：2026-12-15
- 负责人：陈星洁
- 个人分支：`feature/cxj-mvp-p6`
- 集成分支基线：`feature/mvp-wednesday@16093cf`
- 已合入的 DyH P5 基线：`84411b4`、`cfafb5c`、`97104b3`、`a315b1b`

## 1. 生成页

接口：

```text
POST /api/generation/request
```

- 不使用旧接口 `/api/question/generate`；
- 页面按 `data.source` 显示：
  - `llm` → 实时 LLM 生成
  - `cache` → LLM 缓存题
  - `frozen` → 冻结题库
  - `null` → 无可用来源
- 展示 `data.note` 与 `msg`，失败时保留 `data.status`、`job_id` 和 `request_id`；
- `data.items[*].options` 只按数组处理，不转换为 `{A,B,C,D}` 字典；
- 所有返回题目在前端再次过滤 `is_placeholder=true`。

## 2. 组卷与个性化练习

主链路继续使用：

```text
POST /api/paper/compose-preview
POST /api/papers/personalized-preview
```

- 比例字段提交前检查 `1.0 ± 0.02`；
- 当 `success=false` 但 `data` 非空时，继续展示：
  - `constraint_report`
  - 请求题量 / 实际题量
  - 请求总分 / 实际得分
  - IRT 难度分布
  - 说明与已选题目
- 页面不调用严格 `/api/paper/compose` 的字典型 options；
- 所有 `selected_items` 再经过 `is_placeholder !== true` 过滤。

## 3. 导出

页面仅使用实际文件下载接口：

```text
GET /api/papers/{paper_id}/export?format=json|docx&include_answers=...
```

不将 `POST /api/papers/export` 当作文件下载接口。导出前由后端再次过滤占位题。

## 4. 前端兜底

新增统一函数：

```text
isVisibleQuestion(item)
visibleQuestions(items)
```

已应用于题目列表、审核队列、生成结果、组卷结果、个性化练习和生成题库列表。

## 5. 验证

```text
全仓库离线回归：192 passed
JavaScript 语法检查：通过
P5 相关测试：15 passed
P6 前端契约测试：3 passed
```

接口冒烟：

- 无 API Key 时：`source=cache`，5 题，options 均为数组，无占位题；
- 缓存不足时：`source=frozen`，6 题，无占位题；
- 无可用约束：`success=false`、`data.status=failed`、`source=null`，`note/msg` 非空；
- compose-preview 冲突：`success=false` 但 `data` 保留 100 题和 7 项 `constraint_report`；
- 正常组卷：10 题，JSON 导出 HTTP 200，内容类型 `application/json`。

说明：本轮本地未配置真实 LLM API Key，`source=llm` 由 DyH P5 自检及后端测试覆盖，前端按同一 `source` 字段接收。
