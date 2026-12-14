# MVP Data Check Report v1

更新时间：2026-12-14  
负责人：HJY  
数据来源：

```text
data/frozen/408/v3.3_unified_baseline_release/408_question_bank_v3.jsonl
```

生成脚本：

```text
utils/hjy-week4/build_mvp_question_subset_v1.py
```

输出题集：

```text
docs/integration/hjy-week4/mvp/mvp_question_subset_v1.jsonl
```

## 1. 总量

| 口径 | 数量 |
|---|---:|
| MVP 题目总数 | 60 |
| 唯一 `question_id` | 60 |
| 占位题 | 0 |
| `validation_status=passed` | 60 |
| 选项数为 4 的题目 | 60 |
| 空 `stem_text` | 0 |
| 空 `explanation_text` | 0 |
| 空 `primary_kp_id` | 0 |
| 空 `primary_kp_name` | 0 |
| 空 `difficulty_level` | 0 |
| 空 `bloom_level` | 0 |

## 2. 学科分布

| 学科 | 数量 |
|---|---:|
| 数据结构 | 15 |
| 计算机组成原理 | 15 |
| 操作系统 | 15 |
| 计算机网络 | 15 |

## 3. 难度分布

| 难度 | 数量 |
|---|---:|
| easy | 16 |
| medium | 32 |
| hard | 12 |

## 4. Bloom 分布

| Bloom | 数量 |
|---|---:|
| remember | 2 |
| understand | 23 |
| apply | 25 |
| analyze | 10 |

## 5. 来源分布

| 来源 | 数量 |
|---|---:|
| seed | 51 |
| kg_rag_generated | 9 |

## 6. 知识点覆盖

| 学科 | 唯一主知识点数 |
|---|---:|
| 数据结构 | 13 |
| 计算机组成原理 | 15 |
| 操作系统 | 14 |
| 计算机网络 | 14 |
| 合计 | 54 |

## 7. 结论

1. MVP 题集满足 P1 数量要求。
2. 所有题均为可用题，无占位题。
3. 所有题字段完整，无 P0 blocker。
4. 学科覆盖完整，难度和 Bloom 有一定分布。
5. 可以作为 DyH 和 CxJ 的 MVP 开发基线。
