# 第四周数据侧交接说明 v1

更新时间：2026-12-11  
数据分支：`feature/hjy-data`  
当前基线：`v3.3_unified_baseline`

## 一、当前基线口径

| 口径 | 数量 / 状态 | 说明 |
|---|---:|---|
| 接口基线 | 300 题 | 继续用于 validator、兼容题库、统一接口 |
| 对外可用题基线 | 184 题 | 100 道种子题 + 84 道真实生成题 |
| 回退题 | 116 题 | 已全部标记 `is_placeholder=true`，默认不展示 |
| 验证状态 | 300 / 300 `passed` | validator 通过，不代表占位题内容可用 |
| 种子题难度 / Bloom | 100 题已补齐 | 指标摘要使用 easy 87 / medium 135 / hard 78 |
| draft 标签 | 实际使用标签 106 / 110 | 106 个标签已 reviewed，4 个未使用标签保持 draft |

## 二、给邓誉华

### 你负责

1. 更新生成 Prompt：
   - 增加答案位置均衡约束，目标 A/B/C/D 接近各 25%。
   - 增加批内语义查重，避免同一批生成题内部重复。
2. 重生成 116 道回退题。
3. 重生成后跑 validator，并把结果回填给 HJY。
4. 干扰项相关性不再用词面启发式规则；后续改语义模型或人工抽检。

### HJY 负责

- 提供题库、标签、知识点、Bloom、误解标签和质量口径。
- 审核生成 Prompt 是否满足数据约束。
- 复核重生成题目和失败样例。

### 参考

- `docs/integration/hjy-week4/pre_flight/dyh_feedback_action_plan_v1.md`
- `docs/integration/hjy-week4/pre_flight/unified_baseline_acceptance_review_checklist_v1.md`

## 三、给陈星洁

### 前端过滤规则

1. 默认过滤：
   ```text
   is_placeholder == true
   ```
2. 默认展示 184 道可用题。
3. 300 题只作为接口基线和统计基线，不要直接当作“可用题”展示。
4. 种子题难度 / Bloom 已补齐，前端应直接读取字段，不要默认填充。
5. `notice` 不计入 warning，也不判 invalid。

### 参考文件

- `data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl`
- `data/frozen/408/question_bank_v3/408_question_bank_v3.csv`
- `data/frozen/408/question_bank_v3/408_generation_metrics_v3.csv`
- `data/frozen/408/question_bank_v3/408_generation_metrics_v3_summary.json`

## 四、给 HJY 自己

1. 106 个实际使用标签已更新，后续只补 4 个未使用标签。
2. 100 道种子题的难度 / Bloom 已落地。
3. DyH 重生成后，复核题目质量、答案分布、知识点命中和标签相关性。
4. 统一基线全部通过后，再恢复 LLM 试点、指标面板和组卷任务。

## 五、Prompt 归属澄清

- 第三周 Prompt 模板和 Prompt 包由 HJY 生成。
- 第四周真实 LLM 调用链由 DyH 实现。
- Prompt 的内容口径、质量约束、审核标准仍由 HJY 把关。
- DyH 可以改工程实现和批量生成逻辑，但不要随意改变知识点、Bloom、标签和验证口径。

## 六、可直接发送的消息

### 发给邓誉华

> 116 道回退题已全部标记 `is_placeholder=true`。你现在可以更新生成 Prompt，重点是答案位置均衡和批内语义查重。重生成后跑 validator，把报告和失败样例发我复核。Prompt 的内容口径我来把关，工程调用和批量生成你来实现。

### 发给陈星洁

> 题库口径已更新为 `v3.3_unified_baseline`：接口基线是 300 题，前端默认展示 184 道可用题。请过滤 `is_placeholder=true`。种子题难度 / Bloom 已补齐，请直接读取字段。`notice` 不计入 warning。
