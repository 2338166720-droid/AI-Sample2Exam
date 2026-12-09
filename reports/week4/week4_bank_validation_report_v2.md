# 第四周 300 题基线验证报告 v2（整改后重跑）

- 重跑时间：2026-12-09
- 验证模式：`frozen_bank_audit`（冻结题库审计）
- 数据：`408_question_bank_v3_dyh_mc_compatible.json`（300 题）

## 1. 结果总览

| 指标 | 整改前 | 整改后 |
|---|---:|---:|
| 总题数 | 300 | 300 |
| invalid 题数 | 196 | **0** |
| 通过率 | 34.7% | **100%** |
| hard fail 条数 | 321 | **0** |

整改后 **300/300 全部通过**，不再出现约 199/300 invalid。

## 2. 警告分布（warning，不判 invalid）

| 警告类型 | 条数 | 说明 |
|---|---:|---|
| distractor_relevance | 172 | 干扰项与已复核误解标签的误区无关（试点期 warning） |
| draft_tag | 100 | 误解标签仍为通用模板（未人工复核） |
| option_containment | 49 | 选项语义包含/互斥矛盾（如「仅 I」⊂「仅 I、II」被误判为包含） |
| image_risk | 2 | 解析引用图但题干未提供图内容 |

合计 323 条警告，均为 warning 级，不影响 `is_valid`。

## 3. 修复说明

1. `option_conflict` 的「语义包含 / 互斥矛盾」从 hard fail 降级为 warning（「表述重复」仍为 hard fail），解决 221 次误判。
2. `misconception_tag` 的 draft 标签从 hard fail 降级为 warning，解决 100 次误判。
3. 语义查重增加「排除自身 / 排除同源」逻辑（`frozen_bank_audit` 模式排除同 source 题目）。
4. 干扰项相关性改为 warning（试点期）。

## 4. 失败样例

警告样例已导出到 `reports/week4/week4_bank_validation_samples_v2.csv`（共 323 条），供 HJY 抽查 30 条复核误判率。

## 5. 验收对照

| 验收标准 | 状态 |
|---|---|
| single_choice 可直接通过 schema | ✅ |
| MCQuestion 包含统一契约字段 | ✅ |
| 重跑 300 题后不再出现约 199/300 invalid | ✅（0/300 invalid） |
| 每条失败都有具体原因 | ✅（fail_reasons + fail_details） |
| draft 标签不再导致 hard fail | ✅（warning） |
| HJY 抽查 30 条确认误判率下降 | 待 HJY 复核 |
