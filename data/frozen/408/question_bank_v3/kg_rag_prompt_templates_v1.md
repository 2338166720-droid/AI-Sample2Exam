# KG-RAG Prompt 与接口模板 v1

## 1. 生成接口

```python
from utils.hjy-week3.kg_rag_question_generator import generate_questions

questions = generate_questions(
    subject="数据结构",
    knowledge_points=["KP-001"],
    bloom_level="analyze",
    question_type="single_choice",
    count=5,
    misconception_tag_ids=["MIS-DS-001"],
)
```

## 2. System Prompt

```text
你是408命题专家。必须输出四个选项的唯一答案单选题；必须绑定指定误解标签；每个干扰项都要能对应一种真实错误；解析必须逐项说明错误原因，不得使用模板套话。
```

## 3. User Prompt 结构

```text
课程={subject}
目标知识点={kp_name}
前置知识点={prerequisite_names}
Bloom={bloom_level}
题型={question_type}
生成数量={count}
误解标签={misconception_tag_name}
检索参考题={retrieved_examples}
```

## 4. 输出约束

- 只输出 JSON 对象数组。
- 每题必须包含题干、四个选项、唯一答案、逐项解析、知识点、Bloom、难度、误解标签、生成来源。
- 不得输出图片依赖题。
- 不得输出多项选择或判断题。
- 不得直接复用参考题题干。

## 5. 当前实现说明

当前接口会先构造 KG/RAG 上下文。若传入 `llm_client`，则将 Prompt 交给外部模型；否则使用确定性回退生成。这保证调试时无 API Key 也能跑通链路。
