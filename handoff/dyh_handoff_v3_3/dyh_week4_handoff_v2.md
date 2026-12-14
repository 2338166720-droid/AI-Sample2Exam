# DyH 第四周数据侧交接说明 v2

> 已归档：本文件是 2026-12-11 的过程记录，不是当前 MVP 主交接依据。  
> 最新版本请看：`docs/integration/hjy-week4/mvp/dyh_mvp_handoff_v1.md`

更新时间：2026-12-11  
统一基线：`v3.3_unified_baseline`  
基线分支：`feature/hjy-data`  
基线提交：`315327a`  
当前审计结果：`audit_passed=True`

## 1. 当前结论

本次是 **重生成工作交接**，不是新一轮预检整改任务。当前数据基线已经冻结，接口映射和当前适配器可以直接使用；除非你拉取后发现接口变更阻塞，否则不需要先等 HJY 再发布其他整改。

## 2. 基线口径

| 口径 | 数量 |
|---|---:|
| 接口/统计基线 | 300 |
| 对外可用题 | 184 |
| 占位回退题 | 116 |
| 种子题 | 100 |
| KG-RAG 生成题 | 84 |
| 确定性回退题 | 116 |

当前全部题目为 `single_choice`。来源枚举只使用：

```text
seed
kg_rag_generated
kg_rag_deterministic_fallback
```

不要使用 `sample2exam_seed`，也不要把单选题写成 `multiple_choice`。

## 3. 你需要做的事

1. 合入或切换到最新 `origin/feature/hjy-data`。
2. 在仓库根目录运行：

   ```powershell
   python utils/hjy-week4/audit_baseline.py
   ```

   必须得到 `audit_passed=True`。

3. 从 `408_question_bank_v3.jsonl` 中筛选 `source_type == "kg_rag_deterministic_fallback"` 且 `is_placeholder == true` 的 116 题，作为本轮重生成输入。
4. 更新生成 Prompt，并保证以下约束：
   - 题干、四个选项、答案、解析完整；
   - 答案位置均衡，A/B/C/D 接近各 25%；
   - 批内语义查重，避免同义改写和仅换数字的重复；
   - 每个干扰项绑定真实误解标签，并写明具体错因；
   - 知识点、Bloom、题型、来源和生成追溯保持可追溯；
   - 不改变其他 184 道可用题。
5. 重生成后先跑 validator，再输出以下交付物：
   - `regenerated_questions_v1.jsonl`
   - `regenerated_questions_trace_v1.jsonl`
   - `regeneration_validation_report_v1.md`
   - `regeneration_failure_samples_v1.jsonl`
   - 答案位置分布
   - 知识点命中分布
   - 标签相关性抽查说明
   - 语义查重说明
6. 把以上结果交给 HJY 统一复核。复核通过后才允许替换当前占位题或进入合并阶段。

## 4. 交付前必须自查

| 检查项 | 要求 |
|---|---|
| 题目数量 | 116 道 |
| ID 规则 | 新 ID 或可映射 ID，禁止与现有 184 道可用题冲突 |
| 字段 | 不低于 `408_question_schema_v2_2.json` 要求 |
| 题型 | 全部 `single_choice` |
| 答案 | 在 A/B/C/D 内，且分布接近均衡 |
| 选项 | 无重复、无互相包含导致的歧义 |
| 解析 | 逐项解释干扰项错因 |
| 追溯 | 每题都有 Prompt、来源、参数和生成时间/批次 |
| 占位标记 | 只有复核通过后才允许移除 `is_placeholder` 或将其改为 `false` |

## 5. 特别提醒

1. 旧的“9 道占位题”口径已废弃，当前是 116 道。
2. 旧的 `multiple_choice` 单选映射问题已处理，不要继续沿用。
3. 不要手改 `408_generation_metrics_v3_summary.json`。
4. 不要直接把 300 题作为前端可用题。
5. 交接前先确认对方当前分支、commit、已改文件、测试结果和阻塞项。
