# 前端指标统计面板维度需求 v1

## 数据来源

当前版本使用：

```text
data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl
data/frozen/408/question_bank_v3/408_question_bank_v3.csv
data/frozen/408/question_bank_v3/408_generation_metrics_v3_summary.json
```

其中 `408_question_bank_v3.jsonl` 是 300 题唯一基线；`408_question_bank_v3.csv` 是可读展示版；`408_generation_metrics_v3_summary.json` 是指标面板优先读取的结构化摘要。

不要再用 84 题的 `kg_rag_generated_questions_v3_2_frozen.jsonl` 作为面板取数口径。300 题基线中有 116 道离线确定性回退题，可用于接口联调，但不要默认放进对外演示。

## 面板模块

### 1. 核心指标卡

| 展示项 | 说明 |
|---|---|
| 题目总数 | 当前冻结题库中的题目数量 |
| 自动校验通过率 | `validation_status=passed` 的比例 |
| 生成请求成功率 | 有有效生成结果的请求比例 |
| 知识点覆盖数 | 去重后的 `primary_kp_id` 数量 |

### 2. 分布图

| 维度 | 展示方式 |
|---|---|
| 难度分布 | easy / medium / hard 柱状图 |
| 学科分布 | 按学科统计柱状图 |
| Bloom 分布 | 按 Bloom 层级统计柱状图 |
| 答案分布 | A / B / C / D 分布图 |

### 3. 质量明细

| 展示项 | 说明 |
|---|---|
| 平均解析长度 | `analysis` 平均字符数 |
| 最短解析长度 | `analysis` 最短字符数 |
| 最长解析长度 | `analysis` 最长字符数 |
| 每个知识点题量 | 按 `primary_kp_id` 分组统计 |

### 4. 指标文件读取说明

优先读取 `408_generation_metrics_v3_summary.json`，它已经包含核心指标、答案分布、解析长度和每个知识点题量。

如果只读取 CSV 长表 `408_generation_metrics_v3.csv`，需要按 `dimension` 过滤：

| 面板模块 | CSV dimension |
|---|---|
| 学科分布 | `按学科` |
| Bloom 分布 | `按Bloom层级` |
| 难度分布 | `按难度` |
| 来源分布 | `按生成来源` |
| 答案分布 | `按答案` |
| 每个知识点题量 | `按知识点` |
| 解析长度 | `解析长度` |

## 排序建议

1. 难度分布按 `easy -> medium -> hard` 固定顺序。
2. Bloom 分布按 `remember -> understand -> apply -> analyze -> evaluate -> create` 固定顺序。
3. 知识点分布按 `primary_kp_id` 升序。
4. 学科分布按题量降序。

## 空值处理

1. 没有数据时显示 `0` 或 `0%`，不要显示 `NaN`。
2. `misconception_tag` 可为空，不作为本面板必填指标。
3. 所有分布缺失的 key 不建议前端补默认值，以接口返回为准。
4. 题库中未标注的难度、Bloom 或其他维度会显示为 `unlabeled`，前端不要把空字符串单独渲染成无名柱状图。
