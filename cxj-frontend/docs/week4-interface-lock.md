# 第四周三方接口对齐锁定说明

- 更新时间：2026-12-13
- 对齐对象：胡金燕数据分支 `feature/hjy-data`、邓誉华智能体分支 `feature/dyh-llm`、前端分支 `feature/cxj-week4`
- 目标：前端、智能体校验和数据源使用同一套 300 题字段口径，避免重复转换和字段漂移。

## 1. 题库权威来源

胡金燕更新后的题库统一放在：

```text
data/frozen/408/question_bank_v3/
```

| 文件 | 用途 |
|---|---|
| `408_question_bank_v3.jsonl` | 程序读取的完整 300 题权威数据 |
| `408_question_bank_v3.csv` | 前端展示和人工核查 |
| `408_question_bank_v3_dyh_mc_compatible.json` | 已弃用：旧版 `multiple_choice` 兼容文件，不得作为正式输入 |
| `408_generation_metrics_v3.csv` | 指标面板汇总 |
| `kg_rag_generation_trace_v3.jsonl` | 生成追溯 |
| `408_misconception_distractors_v3.jsonl` | 干扰项与误解标签说明 |

前端 `GET /api/generated-questions` 和指标接口已经切换到上述新目录，不再读取旧的 `generated_questions/408_question_bank_v3.csv`。

## 2. 与邓誉华 `MCQuestion` 的字段映射

当前生成题在仓库中的正式题型是 `single_choice`，不再读取旧的兼容 JSON。只有确实调用旧版 `MCQuestion` 接口时，才在请求边界进行类型适配。

| 题库字段 | `MCQuestion` 字段 |
|---|---|
| `question_id` / `id` | `question_id` |
| `stem` / `stem_text` | `stem` |
| `options: [{label,text}]` | `options: {A: ..., B: ...}` |
| `answer` | `answer` |
| `primary_kp_name` | `knowledge_point` |
| `difficulty_level` / `difficulty` | `difficulty` |
| `bloom_level` | `bloom_level` |
| `misconception_tag` / `misconception_tag_id` | `misconception_tag` |
| `analysis` / `explanation_text` | `analysis` |
| `source_type` | `source` |

v3.3 起 300 题 `question_type` 已统一为 `single_choice`，前端显示为“单选题”。是否使用兼容 JSON 由智能体侧决定，前端运行时不依赖该文件。

## 3. 邓誉华校验接口新增失败分类

固定接口路径和请求模型不变，新增校验只扩展 `ValidationReport.fail_categories`：

- `schema_error`：Schema、格式或题干可解性错误；
- `answer_error`：答案与解析冲突、解析缺失；
- `knowledge_mismatch`：知识点不在库内或误解标签仍是模板；
- `semantic_duplicate`：语义重复；
- `option_conflict`：选项冲突、歧义或干扰项偏离；
- `code_run_error`：编程题运行错误。

前端不硬编码失败分类，直接遍历接口返回的 `fail_category_distribution`，因此新增分类无需修改面板结构。

## 4. 编程题测试用例字段

胡金燕测试用例统一使用：

```json
{
  "input": "()",
  "expected_output": "true"
}
```

旧的 `expected` 字段已废弃，不能进入 `ValidateCodeRequest` 或代码执行器。

## 5. 前端展示口径

- 300 题原始题型混用 `单选题` / `single_choice`；
- 列表显示统一为“单选题”；
- 详情保留原始字段，不暴露外部来源网址；
- 300 题默认可用口径为 184，完整 300 题只在显式 `include_fallback=true` 或指标基线中展示；
- 300 题知识点覆盖为 110 / 110，184 道可用题覆盖为 90 / 110；
- 种子题难度和 Bloom 数据已补齐，但当前按 DyH v3 交接口径暂显示 `unlabeled`，不填写推测值；
- 误解标签筛选使用 v2 标签库，共 110 条，其中 106 条 `reviewed`、4 条 `draft`；
- Warning 与 Notice 分开展示，当前为 0 / 100，Notice 不计失败率。

## 6. 本轮对齐验证

```text
tests/test_week2_api.py
tests/test_hjy_alignment.py
tests/hjy-week3/test_dyh_validation_adapter.py
```

以上 39 项测试通过，覆盖：

- 300 题唯一 ID、选项和答案；
- 300 题全部转换为 `MCQuestion`；
- 误解标签 v2、干扰项相关性；
- 题干可解性和无图风险；
- 前端生成题库列表与详情接口。

