# hjy-week3 生成模块

## 文件
- `kg_rag_question_generator.py`：KG-RAG 出题接口与离线回退模式。
- `generate_misconception_distractors.py`：误解标签干扰项生成。
- `finalize_week3.py`：本周批量生成、校验、合并脚本。
- `dyh_validation_adapter.py`：仅用于旧版只接受 `multiple_choice` 的请求边界转换；正式题库保持 `single_choice`，预生成的兼容 JSON 已弃用。

## 基本用法
```python
from kg_rag_question_generator import generate_questions

questions = generate_questions(
    subject="数据结构",
    knowledge_points=["KP-001"],
    bloom_level="analyze",
    question_type="single_choice",
    count=5,
    misconception_tag_ids=["MIS-DS-001"],
)
```

## 干扰项生成
```bash
python utils/hjy-week3/generate_misconception_distractors.py \
  --input data/frozen/408/question_bank_v3/408_generated_questions_v3.jsonl \
  --output data/frozen/408/question_bank_v3/408_misconception_distractors_v3.jsonl
```

## dyh 接口适配
```bash
python utils/hjy-week3/dyh_validation_adapter.py \
  --input data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl \
  --output data/frozen/408/question_bank_v3/408_question_bank_v3_dyh_mc_compatible.json
```

字段映射和题型转换规则见：

```text
docs/integration/hjy-week3/dyh_interface_alignment.md
```

## 说明
- 当前 `kg_rag_question_generator.py` 支持传入 `llm_client` 接入真实模型。
- 未传 `llm_client` 时使用确定性回退模式，便于离线跑通链路。
