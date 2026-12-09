# 与智能体板块（dyh）第三周接口对齐说明

## 1. 对齐范围

本文档对齐 `feature/dyh-llm` 提供的三类能力：

| 能力 | 入口 | 用途 |
|---|---|---|
| 选择题验证 | `ValidateQuestionRequest` / `POST /api/question/validate` | 在生成后前置校验 Schema、答案、知识点、语义重复和选项冲突 |
| 质量报告 | `QualityReportRequest` / `POST /api/quality/report` | 输出验证报告与置信度 |
| 编程题执行 | `ValidateCodeRequest` / `CodeExecutor.run_test_cases` | 对典型编程题做 stdin/stdout 用例验证 |

## 2. 字段映射

内部 408 题库字段与 `MCQuestion` 的映射如下：

| 内部字段 | dyh `MCQuestion` 字段 | 转换规则 |
|---|---|---|
| `question_id` 或 `id` | `question_id` | 直接映射；种子题使用 `id` |
| `stem` 或 `stem_text` | `stem` | 若存在 HTML，则转纯文本 |
| `options: [{label,text}]` | `options: Dict[str,str]` | 转成 `{"A":"...", "B":"...", ...}` |
| `answer` | `answer` | 直接映射，并校验答案必须存在于选项 key |
| `primary_kp_name` | `knowledge_point` | 使用知识点名称；`primary_kp_id` 只保留在内部追溯数据中 |
| `difficulty_level` 或 `difficulty` | `difficulty` | `difficulty_level` 优先；数字难度按 `1/2=easy, 3=medium, 4/5=hard` |
| `bloom_level` | `bloom_level` | 直接映射；种子题缺省时使用 `understand` |
| `misconception_tag` 或 `misconception_tag_id` | `misconception_tag` | 优先使用误解标签名称 |
| `analysis`、`explanation_text`、`explanation_html` | `analysis` | 按优先级取值；HTML 转纯文本 |
| `source_type` 或 `source` | `source` | `source_type` 是内部权威字段；外发字段名仍为 `source`。当前基线取值为：种子题 `seed`，早期生成题 `kg_rag_generated`，回退题 `kg_rag_deterministic_fallback`。种子题缺省时也统一为 `seed`，不要使用 `sample2exam_seed` 判断 |

## 3. 题型映射

当前 `dyh` 的 `QuestionType` 枚举已补充 `single_choice`。适配器按以下规则映射：

| 内部题型 | dyh 外部题型 |
|---|---|
| `single_choice` / `单选题` | `single_choice` |
| `多选题` | `multiple_choice` |
| `true_false` / `判断题` | `true_false` |
| `short_answer` / `简答题` | `short_answer` |
| `programming` / `编程题` | `programming` |

冻结题库 `408_question_bank_v3.jsonl` 中的 `single_choice` 不修改，语义仍表示“单项选择题”；外发适配层也统一输出 `single_choice`。不要再把 `multiple_choice` 当作“单选题”的别名。

注意：当前 300 题中有 100 道种子题的内部题型是中文 `单选题`，另外 200 道生成题是英文 `single_choice`。两种值在适配层都会转成同一个外发题型，前端按题型统计时不要直接对原始 CSV 分组。

## 4. 编程题字段修正

`docs/integration/hjy-week3/deliverables/03_典型编程题与测试用例集_v1.json` 已从 `expected` 改为 `expected_output`，与 `TestCodeCase` 契约一致：

```json
{
  "input": "1\\n2",
  "expected_output": "3"
}
```

## 5. 使用方式

### 5.1 生成 dyh 可读的 300 题文件

```bash
python utils/hjy-week3/dyh_validation_adapter.py \
  --input data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl \
  --output data/frozen/408/question_bank_v3/408_question_bank_v3_dyh_mc_compatible.json
```

PowerShell 用户请使用下面这一行，避免反斜杠续行符不兼容：

```powershell
python utils/hjy-week3/dyh_validation_adapter.py --input data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl --output data/frozen/408/question_bank_v3/408_question_bank_v3_dyh_mc_compatible.json
```

该文件包含 300 个 `MCQuestion` 兼容 dict，可直接作为批量验证或质量报告的输入。

### 5.2 生成单题验证请求

```bash
python utils/hjy-week3/dyh_validation_adapter.py \
  --input data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl \
  --pool data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl \
  --output validation_request.json \
  --mode request
```

PowerShell 用户请使用下面这一行：

```powershell
python utils/hjy-week3/dyh_validation_adapter.py --input data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl --pool data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl --output validation_request.json --mode request
```

`--mode request` 会转换第一题，并可选附带 `question_pool`，输出形如：

```json
{
  "question": { "question_id": "...", "question_type": "single_choice" },
  "question_pool": [ { "question_id": "...", "question_type": "single_choice" } ]
}
```

### 5.3 Python 直接调用

```python
import sys
sys.path.insert(0, "utils/hjy-week3")

from dyh_validation_adapter import load_jsonl, to_validate_question_request

records = load_jsonl("data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl")
request = to_validate_question_request(records[0], records)
```

## 6. 本次冒烟验证

已验证：

- 300 道题全部转换成功；
- `question_id` 无重复；
- 当前 300 题外发题型统一为 `single_choice`；
- 选项 key 为 A/B/C/D；
- 每题答案都存在于选项 key 中；
- 编程题测试用例字段已改为 `expected_output`。
