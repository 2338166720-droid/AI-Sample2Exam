# HJY_Week3 联调交接说明

## 1. 给智能体板块

优先读取：

```text
05_最终300题库_v3/408_question_bank_v3.jsonl
05_最终300题库_v3/408_generated_questions_v3.jsonl
05_最终300题库_v3/408_misconception_distractors_v3.jsonl
```

接口入口：

```python
import sys
sys.path.insert(0, "utils/hjy-week3")
from kg_rag_question_generator import generate_questions
```

可按学科、知识点、Bloom、题型和数量生成题目。当前返回结构可直接进入验证模块。

## 2. 给前端板块

展示可直接使用：

```text
05_最终300题库_v3/408_question_bank_v3.csv
05_最终300题库_v3/408_generation_metrics_v3.csv
```

建议展示维度：

- 学科分布
- Bloom 层级分布
- 难度分布
- 生成来源
- 知识点覆盖
- 每题解析与标签

## 3. 给验证/执行模块

- 单选题读取 `options` 与 `answer`。
- 知识点读取 `primary_kp_id`。
- Bloom 读取 `bloom_level`。
- 干扰项解释读取 `408_misconception_distractors_v3.jsonl`。
- 生成追溯读取 `kg_rag_generation_trace_v3.jsonl`。

## 4. 注意事项

- 最终题库为 300 道：100 道种子题 + 200 道生成题。
- 本轮新增题使用确定性回退生成模式，接口已预留 LLM client。
- 若后续用真实 LLM 重新生成，需重新跑校验并人工抽查答案正确性。
