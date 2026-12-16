# Sample2Exam MVP 主链路联调问题记录 v5

更新时间：2026-12-16  
适用分支：`feature/mvp-wednesday`  
责任人：HJY  
用途：记录 DyH、CxJ 联调过程中发现的阻塞问题。

---

## 1. 使用规则

1. 每个问题一行，重复出现问题追加新行，不覆盖旧行。
2. `severity=blocker` 的问题必须修复后才能冻结。
3. `owner` 只能填 DyH 或 CxJ。
4. `status` 只允许：

```text
open
in_progress
resolved
rejected
```

---

## 2. 问题记录表

| Issue ID | 发现时间 | 阶段 | 页面或接口 | 问题描述 | 期望结果 | 实际结果 | 严重程度 | Owner | Status | 修复说明 | 验证人 |
|---|---:|---|---|---|---|---|---|---|---|---|---|
| ISSUE-V5-001 | 2026-12-16 | P0 | 契约 | 示例问题：接口字段含义不清 | DyH 和 CxJ 都能按文档实现 | 字段含义存在歧义 | blocker | HJY | resolved | 已在 `mvp_flow_contract_v5.md` 补充 | HJY |
|  |  |  |  |  |  |  |  |  |  |  |  |

---

## 3. 阻塞项统计

| 阶段 | Blocker 数量 | 已解决数量 | 未解决数量 |
|---|---:|---:|---:|
| P0 契约 | 0 | 0 | 0 |
| P1 后端 | 0 | 0 | 0 |
| P2 前端 | 0 | 0 | 0 |
| P3 联调 | 0 | 0 | 0 |

---

## 4. 冻结条件

满足以下条件后，本轮才能冻结：

1. 所有 blocker 均为 `resolved`。
2. 所有非 blocker 问题有明确处理结论。
3. HJY 已完成最终验收。
4. DyH 和 CxJ 已确认无未提交阻塞修复。
