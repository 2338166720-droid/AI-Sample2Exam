# CxJ 第四周前端/展示侧交接说明 v2

> 已归档：本文件是 2026-12-11 的过程记录，不是当前 MVP 主交接依据。  
> 最新版本请看：`docs/integration/hjy-week4/mvp/cxj_mvp_handoff_v1.md`

更新时间：2026-12-11  
统一基线：`v3.3_unified_baseline`  
基线分支：`feature/hjy-data`  
基线提交：`315327a`  
当前审计结果：`audit_passed=True`

## 1. 当前结论

你的前置基础数据整改已在昨天的版本中处理，本包不重复旧整改要求。当前需要做的是：合入 v3.3 统一基线，按新的 `is_placeholder` 规则过滤展示，并完成指标面板自检。

## 2. 当前基线口径

| 口径 | 数量 |
|---|---:|
| 接口/统计基线 | 300 |
| 对外可用题 | 184 |
| 占位回退题 | 116 |
| 种子题 | 100 |
| KG-RAG 生成题 | 84 |

前端列表、组卷演示和对外页面默认只展示非占位题。推荐按兼容缺失字段的方式判断：

```text
not is_placeholder
```

等价写法是 `is_placeholder != true`。不要只写 `is_placeholder == false`，因为当前 300 题基线中，非占位题可能没有该字段。

占位题必须默认过滤。它们只保留在 300 题接口/统计基线中，等待 DyH 重生成。

## 3. 你需要做的事

1. 合入或切换到最新 `origin/feature/hjy-data`。
2. 在仓库根目录运行：

   ```powershell
   python utils/hjy-week4/audit_baseline.py
   ```

   必须得到 `audit_passed=True`。

3. 检查题库取数路径：
   - 结构化数据读取 `408_question_bank_v3.jsonl`；
   - 人工查看/表格展示读取 `408_question_bank_v3.csv`；
   - 指标面板优先读取 `408_generation_metrics_v3_summary.json`。
4. 前端列表和详情按 `is_placeholder=true` 默认过滤，确认列表数量为 184。
5. 难度、Bloom、知识点、来源直接读取题库字段：
   - `difficulty_level`
   - `bloom_level`
   - `primary_kp_id`
   - `kp_name`
   - `source_type`
   - `question_type`
6. 指标面板至少检查：
   - 学科分布；
   - 难度分布；
   - Bloom 分布；
   - 答案分布；
   - 来源分布；
   - 知识点覆盖/题量；
   - 解析长度；
   - 可用题与占位题数量分离。
7. 完成后交付：
   - 前端自检截图；
   - `frontend_baseline_check_v1.md`；
   - 列表数量、过滤结果和指标面板检查记录；
   - 如仍有问题，输出 `frontend_issue_list_v1.md`。

## 4. 合入后自检点

1. 如果前端代码仍有 `source_type == "seed"` 就隐藏难度/Bloom 的旧逻辑，需要删除该特判；当前种子题字段已补齐。
2. `notice` 不计入 `warning`，也不判 `invalid`。
3. 不要把 84 题 `kg_rag_generated_questions_v3_2_frozen.jsonl` 当作 300 题面板取数口径。
4. 不要手改 `408_generation_metrics_v3_summary.json`；需要更新时由数据侧脚本重新生成。
5. 如果 DyH 后续重生成完成，前端继续以 HJY 发布的新版本为准，不要提前展示未复核题。

## 5. 特别提醒

1. 当前可用题是 184，不是 300。
2. 当前占位题是 116，不是旧的 9。
3. 单选题统一是 `single_choice`，不要按 `multiple_choice` 处理。
4. 数据文件冲突时，以 `v3.3_unified_baseline` 为准。
5. 交接前先确认对方当前分支、commit、已改文件、测试结果和阻塞项。
