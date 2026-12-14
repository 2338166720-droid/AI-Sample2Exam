# 前端正式数据源检查记录

- 检查日期：2026-12-13
- 依据：胡金燕第四周交接包 `cxj_handoff.zip`

## 1. 旧路径

| 模块 | 旧路径 | 问题 |
|---|---|---|
| 主题目列表 | `data/frozen/408/408_questions_v2_4_1.jsonl` | 846 题，不是当前 300 题正式基线 |
| 指标面板 | `data/frozen/408/generated_questions/` | 含旧的派生统计，缺少答案分布、知识点题量和解析长度 |

## 2. 新路径

| 模块 | 新路径 | 结果 |
|---|---|---|
| 主题目列表 | `data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl` | 300 题 |
| 可读展示 | `data/frozen/408/question_bank_v3/408_question_bank_v3.csv` | 300 题 |
| 指标长表 | `data/frozen/408/question_bank_v3/408_generation_metrics_v3.csv` | 已切换 |
| 指标摘要 | `data/frozen/408/question_bank_v3/408_generation_metrics_v3_summary.json` | v3.3 面板优先读取 |
| dyh 兼容数据 | `data/frozen/408/question_bank_v3/408_question_bank_v3_dyh_mc_compatible.json` | 旧版 `multiple_choice`，已弃用，不参与运行 |

## 3. 默认演示口径

- 完整冻结基线：300 题；
- 默认题目列表：184 题；
- 默认生成/组卷候选池：184 题；
- 默认排除：116 道 `kg_rag_deterministic_fallback`；
- 默认排除：`is_placeholder=true`；当前 116 道回退题全部标记为占位题，其中 9 道是优先修复候选；
- 显式传 `include_fallback=true` 时可查看完整 300 题。

## 4. 一致性结果

- 题目总数：300；
- 唯一 ID：300；
- 种子题：100；
- 生成题：200；
- 验证通过：300；
- 知识点覆盖：110；
- 184 道可用题知识点覆盖：90；
- 答案分布：A 148 / B 68 / C 50 / D 34；
- 难度分布：easy 87 / medium 135 / hard 78；
- Bloom 分布：remember 4 / understand 90 / apply 166 / analyze 40；
- 来源分布：seed 100 / KG-RAG 生成 84 / 确定性回退 116。
- Warning：0；Notice：100（不计失败率）；
- 占位题：116。

## 5. 已知数据差异

- 新 300 题 JSONL 的 `images` 字段为空，因此正式 300 题页面没有可展示图片；
- 旧 846 题库里保留了 169 道含图题和图片文件，但不会混入正式 300 题列表；
- v3.3 的 100 道种子题已经补齐难度和 Bloom，但按 DyH 第四周 v3 交接口径，界面暂显示 `unlabeled`，等待 HJY 最终确认后再启用。

## 6. 结论

前端主列表、生成题库页和指标面板已经统一到 `question_bank_v3`。旧的 846 题数据仅作为图片资源和历史兼容数据保留，不再作为当前页面数量口径。

