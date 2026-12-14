# 缺口知识点补充批次前端核验 v1

- 核验日期：2026-12-13
- 输入包：`week4——v2.zip`
- 包 SHA256：`fa24e3b0a862163372f2ffd372713893515345d51d3b0639e88f7bc317331b14`
- 前端分支：`feature/cxj-week4`

## 1. 补充批次内容

目录：

```text
week4/deliverables/optional_gap_kp_supplement/
```

| 知识点 | 题号 | 答案 | 验证状态 | 审核状态 |
|---|---|---|---|---|
| KP-100 TCP拥塞控制 | `GEN-408-SUP-KP-100-001` | A | valid | valid |
| KP-101 UDP协议 | `GEN-408-SUP-KP-101-001` | B | valid | pending_review |
| KP-102 应用层协议 | `GEN-408-SUP-KP-102-001` | C | valid | valid |
| KP-109 网络层辅助协议 | `GEN-408-SUP-KP-109-001` | D | valid | valid |
| KP-110 交换方式 | `GEN-408-SUP-KP-110-001` | A | valid | valid |

核验结果：

- 补充题数量：5 / 5；
- 知识点：KP-100 / 101 / 102 / 109 / 110；
- 答案分布：A 2 / B 1 / C 1 / D 1；
- `is_placeholder=true`：5 / 5；
- 验证状态：valid 5 / 5；
- 质量审核状态：valid 4 / pending_review 1；
- 补充题题号统一为 `GEN-408-SUP-*`，与 116 道主批次的 `GEN-408-PH-*` 不混用。

## 2. 与主批次和冻结基线的关系

- 116 道 LLM 候选主批次仍独立存在，答案分布 A/B/C/D 各 29；
- 5 道补充题不混入 116 道主批次，也不进入当前前端默认题库；
- `data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl` 未被修改；
- 当前冻结题库仍为 300 题，其中 184 道可用、116 道占位；
- 184 道可用题知识点覆盖仍为 90 / 110，前端继续显示 184 题；
- 指标面板仍按 300 题接口基线和 184 题可用口径分别统计。

## 3. 模拟回填信息

DyH 另提供 `simulated_backfill_validation_300.md`：

- 使用临时副本模拟 116 道按映射回填；
- 300 / 300 验证通过；
- 全库知识点覆盖恢复为 110 / 110；
- 未改动冻结基线。

该结果只作为复核证据，不作为当前运行数据。

## 4. 当前结论

补充批次满足独立存放要求，可以交给 HJY 决定是否纳入。前端本轮不接入该批次，避免在 116 道主批次尚未验收时改变接口数量、可分页结果或指标口径。

基线审计复核：

```text
audit_passed=True
frozen_total=300
usable=184
placeholder=116
usable_kp=90
```
