# 标签与种子题元数据复核包 v1

## 文件

- `draft_tag_review_package_v1.csv`：92 个回退题实际使用的 draft 标签。
- `seed_metadata_review_package_v1.csv`：100 道种子题的难度 / Bloom 标注复核表。

## 使用方式

1. `draft_tag_review_package_v1.csv`：补齐 `new_description`、`new_wrong_pattern`、`new_generation_hint`、`review_note`，并填 `reviewer`。
2. `seed_metadata_review_package_v1.csv`：补齐 `suggested_difficulty`、`suggested_bloom`，并填 `reviewer`。
3. 复核完成后把两个 CSV 回填给 HJY，再统一入库。
