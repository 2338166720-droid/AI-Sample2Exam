# 第一步最终发布清单

状态：**可发布**

## 1. 最终基线结果

| 检查项 | 结果 |
|---|---|
| 题库数量 | 300 |
| 校验状态 | 300/300 `passed` |
| 种子题数量 | 100 |
| 生成题数量 | 200 |
| 知识点覆盖 | 110 |
| dyh 兼容题库 | 300 |
| `source_type=seed` | 100 |

## 2. 给邓誉华

| 文件 | 用途 |
|---|---|
| `data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl` | 300 题唯一基线 |
| `data/frozen/408/question_bank_v3/408_question_bank_v3_dyh_mc_compatible.json` | dyh `MCQuestion` 兼容输入 |
| `utils/hjy-week3/dyh_validation_adapter.py` | 内部题库转验证请求 |
| `docs/integration/hjy-week3/dyh_interface_alignment.md` | 字段和题型映射 |
| `docs/integration/hjy-week3/08_联调交接说明.md` | 联调总说明 |

重点口径：种子题来源是 `seed`，不是 `sample2exam_seed`；100 条种子题原始题型是中文 `单选题`。

## 3. 给陈星洁

| 文件 | 用途 |
|---|---|
| `data/frozen/408/question_bank_v3/408_question_bank_v3.csv` | 300 题可读展示版 |
| `data/frozen/408/question_bank_v3/408_generation_metrics_v3.csv` | 指标长表 |
| `data/frozen/408/question_bank_v3/408_generation_metrics_v3_summary.json` | 指标面板优先数据源 |
| `docs/integration/hjy-week3/deliverables/01_前端指标统计面板维度需求_v1.md` | 面板需求 |
| `docs/integration/hjy-week3/deliverables/02_前端指标统计接口字段建议_v1.json` | 接口字段建议 |
| `docs/integration/hjy-week3/08_联调交接说明.md` | 联调总说明 |

重点口径：前端指标统一使用 300 题 `question_bank_v3`；不要读取 84 题 `kg_rag_generated_questions_v3_2_frozen.jsonl`。

## 4. 给自己留档

| 文件 | 用途 |
|---|---|
| `docs/integration/hjy-week4/03_第一步人工复核清单_已复核.md` | 复核证据与最终确认 |
| `docs/integration/hjy-week4/pre_flight/00_启动前整改方案与分工.md` | 整改总方案 |
| `docs/integration/hjy-week4/pre_flight/dyh_整改任务单.md` | 给邓誉华 |
| `docs/integration/hjy-week4/pre_flight/cxj_整改任务单.md` | 给陈星洁 |
| `docs/integration/hjy-week4/pre_flight/hjy_整改任务单.md` | 给自己 |

## 5. 下一步

1. 把本清单中“给邓誉华”的文件和 `dyh_整改任务单.md` 发给邓誉华。
2. 把“给陈星洁”的文件和 `cxj_整改任务单.md` 发给陈星洁。
3. 你按 `hjy_整改任务单.md` 等他们交付后复核。
4. 通过统一基线确认书后，再开始本周 LLM 试点、前端指标扩展和组卷 Demo。
