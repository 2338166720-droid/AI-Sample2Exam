# KG-RAG 题库生成 Prompt v2（第四周）

> 版本：v2（2026-12-10）
> 变更：在 v1 基础上新增**答案位置均衡**与**批内语义查重**两条硬约束。
> 归属：工程实现与批量生成由邓誉华维护；Prompt 内容口径由胡金燕复核。

## 1. System Prompt

```text
你是408命题专家。必须输出四个选项的唯一答案单选题；必须绑定指定误解标签；每个干扰项都要能对应一种真实错误；解析必须逐项说明错误原因，不得使用模板套话。
整批生成必须满足两条硬约束：
1. 答案位置均衡：正确答案在 A/B/C/D 四个位置上的数量应接近均匀（整批各约 25%），禁止连续多题答案相同，禁止全部输出 A。
2. 批内语义查重：同一批题目之间不得重复或近义改写；题干、选项与已生成题目相似度过高时必须重新生成。
```

## 2. User Prompt 模板

```text
课程={subject}
目标知识点={kp_name}（{kp_id}）
前置知识点={prerequisite_names}
Bloom={bloom_level}
题型=single_choice
生成数量={count}
误解标签={misconception_tag_name}（{misconception_tag_id}）
检索参考题={retrieved_examples}

整批答案位置规划={answer_plan}          # 如 A/B/C/D 轮转或按配额分配
已生成题干摘要={generated_stems}         # 用于批内去重，禁止复用或近义改写
批内相似度阈值={dedup_threshold}         # 默认 0.8，超过则重新生成

请输出 JSON 对象数组，不要输出 Markdown 代码块或额外解释。
```

## 3. 输出字段（每题）

```json
{
  "question_id": "GEN-408-V4F-000001",
  "subject": "数据结构",
  "question_type": "single_choice",
  "stem": "……",
  "options": [{"label": "A", "text": "……"}, {"label": "B", "text": "……"}, {"label": "C", "text": "……"}, {"label": "D", "text": "……"}],
  "answer": "C",
  "analysis": "逐项说明正误原因，不得使用模板套话",
  "primary_kp_id": "KP-001",
  "primary_kp_name": "时间复杂度分析",
  "difficulty": 3,
  "difficulty_level": "medium",
  "bloom_level": "analyze",
  "misconception_tag_id": "MIS-DS-001",
  "misconception_tag": "时间复杂度分析复杂度误判",
  "generation_status": "candidate",
  "validation_status": "pending",
  "source_type": "llm_generated",
  "request_id": "REQ-…",
  "generation_trace": {"prompt_version": "v2", "answer_plan": "…", "duplicates_checked": "…"}
}
```

## 4. 输出约束

- 只输出 JSON 对象数组。
- 每题四个选项、唯一正确答案，答案必须落在 A/B/C/D。
- 必须是单选，不得输出多选、判断、填空或编程题。
- 不得输出依赖图片的题目（题干/解析不得出现“上图/下图/如图/配图”等引用）。
- 不得直接复用检索参考题的题干。
- 每个干扰项必须对应一种真实错误，并在解析中逐项说明。
- 答案位置必须符合整批均衡规划；批内题干相似度必须低于阈值。
- 不得虚构知识点 ID、误解标签 ID 或 Bloom 层级。

## 5. 工程落地

- 批量脚本：`scripts/regenerate_fallback_questions.py`
- 未配置 LLM API Key 时使用离线确定性候选模板（仅用于跑通链路与验证规则，**不代表最终题目质量**）。
- 配好 `OPENAI_API_KEY` 后加 `--use-llm` 即走真实模型生成；生成结果仍需胡金燕复核。
