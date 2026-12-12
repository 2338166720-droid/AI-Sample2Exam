# dyh 交接包

版本：`feature/hjy-data` 上已通过第一步复核的最终版。  
日期：2026-12-09。

## 1. 包内文件

| 文件 | 用途 |
|---|---|
| `408_question_bank_v3.jsonl` | 300 题唯一基线，300/300 `passed` |
| `408_question_bank_v3_dyh_mc_compatible.json` | `MCQuestion` 兼容题库 |
| `dyh_validation_adapter.py` | 内部题库转验证请求 |
| `dyh_interface_alignment.md` | 字段和题型映射说明 |
| `dyh_整改任务单.md` | 本周启动前整改任务 |

## 2. 关键口径

1. 种子题来源统一为 `seed`，不要使用 `sample2exam_seed` 判断。
2. 300 题中有 100 条种子题的原始题型是中文 `单选题`，适配器已统一输出为 `single_choice`。
3. 题库中有 116 条 `kg_rag_deterministic_fallback` 题只用于接口联调，不要用于对外演示。

## 3. 复核状态

第一步人工复核中，题库、兼容题库、适配器和接口说明均已确认通过；接口说明中的 `source` 口径和题型映射已同步修正。
