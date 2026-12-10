# HJY_Week3 联调交接说明

> 第四周最终确认：不要使用旧版 `408_question_bank_v3_dyh_mc_compatible.json`；正式生成题保留 `single_choice`，并以 `408_question_bank_v3.jsonl` 为唯一数据源。

## 1. 给智能体板块

优先读取：

```text
data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl
data/frozen/408/question_bank_v3/408_question_bank_v3_dyh_mc_compatible.json
data/frozen/408/question_bank_v3/408_generated_questions_v3.jsonl
data/frozen/408/question_bank_v3/408_misconception_distractors_v3.jsonl
```

接口入口：

```python
import sys
sys.path.insert(0, "utils/hjy-week3")
from kg_rag_question_generator import generate_questions
```

可按学科、知识点、Bloom、题型和数量生成题目。当前返回结构可直接进入验证模块。

如需直接接入 dyh 的 `MCQuestion`、`ValidateQuestionRequest` 或 `QualityReportRequest`，先使用：

```python
import sys
sys.path.insert(0, "utils/hjy-week3")
from dyh_validation_adapter import load_jsonl, to_validate_question_request

records = load_jsonl("data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl")
request = to_validate_question_request(records[0], records)
```

完整字段映射见 `docs/integration/hjy-week3/dyh_interface_alignment.md`。

`source_type` 是内部权威字段，转换成 dyh 的 `source` 后保持相同取值：

```text
seed
kg_rag_generated
kg_rag_deterministic_fallback
```

不要用 `sample2exam_seed` 判断种子题。另外，300 题中有 100 道种子题的原始 `question_type` 是中文 `单选题`，其余 200 道生成题是 `single_choice`；请以适配器输出为准，不要直接对原始 CSV 按题型分组。

## 2. 给前端板块

展示可直接使用：

```text
data/frozen/408/question_bank_v3/408_question_bank_v3.csv
data/frozen/408/question_bank_v3/408_generation_metrics_v3.csv
data/frozen/408/question_bank_v3/408_generation_metrics_v3_summary.json
```

建议展示维度：

- 学科分布
- Bloom 层级分布
- 难度分布
- 生成来源
- 知识点覆盖
- 答案分布
- 每个知识点题量
- 平均/最短/最长解析长度
- 每题解析与标签

指标面板优先读取 `408_generation_metrics_v3_summary.json`；不要把 84 题的 `kg_rag_generated_questions_v3_2_frozen.jsonl` 作为 300 题面板取数口径。

## 3. 给验证/执行模块

- 单选题读取 `options` 与 `answer`。
- 知识点读取 `primary_kp_id`。
- Bloom 读取 `bloom_level`。
- 干扰项解释读取 `408_misconception_distractors_v3.jsonl`。
- 生成追溯读取 `kg_rag_generation_trace_v3.jsonl`。

## 4. 注意事项

- 最终题库为 300 道：100 道种子题 + 200 道生成题。
- 本轮新增题使用确定性回退生成模式，接口已预留 LLM client。
- 116 道 `kg_rag_deterministic_fallback` 题只用于接口联调，前端默认不要放进对外演示。
- 若后续用真实 LLM 重新生成，需重新跑校验并人工抽查答案正确性。
