# 第五周 MVP 前端接入验收清单 v1

- 日期：2026-12-15
- 分支：`feature/cxj-mvp-p6`
- 结论：P6 前端接入完成，可进入三方 E2E

| 检查项 | 结果 | 说明 |
|---|---|---|
| 生成页调用 `/api/generation/request` | 通过 | 不使用 `/api/question/generate` |
| `data.source` 来源展示 | 通过 | `llm / cache / frozen / null` 四态 |
| `data.note` 与 `msg` 展示 | 通过 | 失败时保留任务数据与 request_id |
| 生成题目 options 类型 | 通过 | 仅按数组处理 |
| 组卷主链路 | 通过 | 使用 `/api/paper/compose-preview` |
| 比例之和校验 | 通过 | `1.0 ± 0.02` |
| `success=false` 但 data 存在 | 通过 | 展示 constraint_report 与请求/实际差异 |
| 个性化练习 | 通过 | 展示实际选中非占位题 |
| 导出接口 | 通过 | GET JSON / DOCX，不使用 POST 预留入口 |
| 占位题二次过滤 | 通过 | 6 个展示链路统一过滤 |
| 页面加载 | 通过 | `app.js` 语法检查通过 |
| 旧接口隔离 | 通过 | 前端代码不调用 `/api/question/generate` |

## 自动化证据

```text
tests/test_p6_frontend_contract.py
tests/test_compose_agent.py
tests/test_p5_generation_fallback.py
全仓库：192 passed
```

## 离线接口冒烟

1. 无密钥生成请求：`source=cache`，5 题；
2. 缓存不足：`source=frozen`，6 题；
3. 无命中条件：`success=false`，`data.status=failed`；
4. 组卷正常：10 题，JSON 导出 200；
5. 组卷硬约束冲突：`success=false`，`data` 与 7 项约束报告保留。

以上题目均不含 `is_placeholder=true`。
