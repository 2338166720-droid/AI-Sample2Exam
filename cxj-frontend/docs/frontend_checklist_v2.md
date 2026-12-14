# 第四周前端整改验收清单 v2

- 检查日期：2026-12-13
- 对应任务：胡金燕 `cxj_整改任务单.md`
- 结论：核心数据路径和字段映射通过，图片题验收因正式 300 题无图片引用而暂不适用。

| 验收项 | 结果 | 证据 |
|---|---|---|
| 主题目列表为 300 题 | 通过 | `/health.dataset_questions == 300` |
| 默认演示题列表为 184 题 | 通过 | 默认排除 116 道确定性回退题 |
| `is_placeholder=true` 过滤 | 通过 | 默认排除；116 道占位题可通过显式筛选查看，其中 9 道为优先修复候选 |
| 指标面板读取 `question_bank_v3` | 通过 | `app/question_metrics.py` |
| 指标优先读取 summary JSON | 通过 | `408_generation_metrics_v3_summary.json` |
| 列表展示题型、难度、Bloom、知识点、验证状态 | 通过 | `QuestionListItem` 与前端口径 |
| 详情展示选项、答案、解析、知识点和标签 | 通过 | `/api/questions/{id}` |
| 生成题展示来源、生成状态、验证状态 | 通过 | `source_type/generation_status/validation_status` |
| 生成追溯 | 通过 | 116 道确定性回退题按 `question_id` 接入 |
| 旧 846 题不再作为页面总量 | 通过 | 页面显示 300 |
| 10 道有图题 | 暂不适用 | 正式 300 题 `images` 字段为空 |
| 生成题字段非空 | 通过 | 200 道生成题含知识点、难度、Bloom 和标签 |

## 仍需数据侧处理

1. 若要求正式 300 题展示图片，需要在 v3 JSONL 中补回 `images` 引用。
2. 生成题 `year` 和 `question_number` 为空，前端使用题目 ID 展示，不影响筛选与详情。
3. v3.3 已为 100 道种子题补齐难度和 Bloom，但当前按 DyH v3 交接口径暂显示 `unlabeled`，等待 HJY 确认后启用。

