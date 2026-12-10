# 第四周 300 题基线验证报告 v3（validator 误报修复后重跑）

- 重跑时间：2026-12-10
- 验证模式：`frozen_bank_audit`
- 数据：`408_question_bank_v3_dyh_mc_compatible.json`（300 题，题型 `single_choice`）

## 1. 结果总览

| 指标 | v2（修复前） | v3（修复后） |
|---|---:|---:|
| 总题数 | 300 | 300 |
| invalid 题数 | 0 | **0** |
| 通过率 | 100% | **100%** |
| option_containment 警告 | 49 | **0** |
| image_risk 警告 | 2 | **1** |

300/300 保持 valid，`option_containment` 与 `image_risk` 误报已消除。

## 2. 警告分布（warning，不判 invalid）

| 警告类型 | 条数 | 处置 |
|---|---:|---|
| distractor_relevance | 172 | 多数干扰项设计合理，启发式噪声偏高（P1，待下一轮收紧） |
| draft_tag | 100 | 标签库尚未完成复核，保留 warning（按约定不改 hard fail） |
| image_risk | 1 | 仅 `408-2019-002`（解析「对于上图」，真实悬空引用，待改题） |

合计 273 条 warning。

## 3. 修复说明

1. **option_containment 误报**（49 → 0）：
   - 移除 `option_conflict_validate` 中的「语义包含（字符串子串）」与「互斥矛盾（反义词对）」判定，仅保留「表述重复（内容完全相同）」。
   - 组合选项（「仅 I」「仅 I、III」）、英文缩写（PSK/DPSK）、单选题互斥、否定前缀（「能保证/不能保证」）不再误判（对齐 R021–R028）。

2. **image_risk 误判**（2 → 1）：
   - 图片引用词收紧为「上图/下图/如图/见图/图所示/见上图/见下图」，「图中」「拓扑图」「示意图」不再触发。
   - `配图` 增加负向前瞻 `(?<!分)`，避免「资源分配图」被误判（对齐 R030）。

3. **失败分类 6 大类**：`fail_categories` 统一为 `schema_error / answer_error / knowledge_mismatch / semantic_duplicate / option_conflict / code_run_error`。

## 4. 失败样例

警告样例已导出到 `reports/week4/week4_bank_validation_samples_v3.csv`（273 条）。

## 5. 验收对照

| 验收标准 | 状态 |
|---|---|
| 300/300 仍然 valid | ✅ |
| option_containment 误报明显下降（R021–R028 不再出现） | ✅（49 → 0） |
| image_risk 不再把「图的遍历」误判为图片 | ✅（2 → 1，仅保留真实悬空引用） |
| 每条 warning 仍能输出具体原因 | ✅ |
| 不新增 hard fail | ✅ |
