# DyH 第四周数据侧交接说明 v2

更新时间：2026-12-11  
统一基线：`v3.3_unified_baseline`  
基线分支：`feature/hjy-data`  
基线提交：`315327a`  
当前审计结果：`audit_passed=True`

## 1. 当前结论

本次是重生成工作交接，不是新一轮预检整改任务。当前数据基线已经冻结，接口映射和当前适配器可以直接使用；除非拉取后发现接口变更阻塞，否则不需要先等 HJY 再发布其他整改。

本地交付包：`handoff/dyh_handoff_v3_3/`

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

## 3. 权威文件

优先读取仓库内文件：

```text
data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl
data/frozen/408/question_bank_v3/408_question_bank_v3_dyh_mc_compatible.json
data/frozen/408/v3.3_unified_baseline_release/408_question_schema_v2_2.json
data/frozen/408/v3.3_unified_baseline_release/408_misconception_distractors_v3.jsonl
data/frozen/408/v3.3_unified_baseline_release/kg_rag_generation_trace_v3.jsonl
data/frozen/408/v3.3_unified_baseline_release/408_knowledge_points_final_v1_locked.csv
data/frozen/408/v3.3_unified_baseline_release/misconception_tags_v2.csv
```

适配器和接口说明在本地包内：

```text
handoff/dyh_handoff_v3_3/dyh_validation_adapter.py
handoff/dyh_handoff_v3_3/dyh_interface_alignment.md
```

## 4. 你需要做的事

1. 合入或切换到最新 `origin/feature/hjy-data`。
2. 在仓库根目录运行 `python utils/hjy-week4/audit_baseline.py`，必须得到 `audit_passed=True`。
3. 从权威题库筛选 `source_type == kg_rag_deterministic_fallback` 且 `is_placeholder == true` 的 116 题。
4. 更新生成 Prompt，并保证：
   - 答案位置均衡，A/B/C/D 接近各 25%；
   - 批内语义查重；
   - 每个干扰项绑定真实误解标签并写明具体错因；
   - 知识点、Bloom、题型、来源和生成追溯可追溯；
   - 不改变其他 184 道可用题。
5. 重生成后先跑 validator，再交付：
   - `regenerated_questions_v1.jsonl`
   - `regenerated_questions_trace_v1.jsonl`
   - `regeneration_validation_report_v1.md`
   - `regeneration_failure_samples_v1.jsonl`
   - 答案位置分布
   - 知识点命中分布
   - 标签相关性抽查说明
   - 语义查重说明
6. 交 HJY 统一复核；通过后才允许替换占位题或进入合并阶段。

## 5. 特别提醒

1. 旧的“9 道占位题”口径已废弃，当前是 116 道。
2. 旧的 `multiple_choice` 单选映射问题已处理，不要继续沿用。
3. 不要手改指标摘要。
4. 不要把 300 题当成前端可用题。
5. 交接前先确认对方当前分支、commit、已改文件、测试结果和阻塞项。
