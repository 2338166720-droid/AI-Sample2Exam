# 邓誉华第四周接口对接锁定说明

- 对接日期：2026-12-09；最近更新：2026-12-13
- 对应交付：`dyh-week4-to-cxj.md`
- 原则：固定接口路径和请求结构不变，只同步枚举、字段和统计口径。

## 1. 质量状态

| `review_status` | 条件 | 前端表现 |
|---|---|---|
| `valid` | 验证通过且综合置信度 ≥ 0.8 | 绿色通过 |
| `pending_review` | 验证通过但综合置信度 < 0.8 | 黄色待审核 |
| `invalid` | 验证不通过 | 红色驳回 |

同时返回 `confidence_level`：

- `high`：≥ 0.8；
- `medium`：0.6—0.8；
- `low`：< 0.6。

质量报告新增 `elapsed_time`，单位为秒。人工审核决定仍为 `approve / reject / return`，与系统预标记的三级状态分开保存。

## 2. IRT 参数

`DifficultyParams` 新增 `calibration_status`。校准方法统一为：

- `girth_2pl`：Girth 2PL 成功；
- `self_2pl`：回退到自研 2PL 矩估计；
- `self_2pl_not_converged`：回退后仍未稳定。

模拟学生能力层级统一为五档：`very_low / low / medium / high / very_high`。

## 3. 六类失败原因

| 标签 | 含义 |
|---|---|
| `schema_error` | Schema、格式或题干可解性错误 |
| `answer_error` | 答案与解析不一致、解析缺失 |
| `knowledge_mismatch` | 知识点不在库内或误解标签模板化 |
| `semantic_duplicate` | 语义重复 |
| `option_conflict` | 选项冲突、歧义或干扰项偏离 |
| `code_run_error` | 编程题运行错误 |

验证 Agent 已按上述标签输出 `fail_categories`，前端和实验统计不再维护旧分类。

## 4. 实验指标

新增 `core/metrics.py` 的 `ExperimentMetrics`，并通过：

```text
GET /api/metrics/experiment
```

返回：

- `overall`；
- `failure_distribution`；
- `knowledge_coverage`；
- `difficulty_distribution`；
- `discrimination_distribution`；
- `failure_samples`。

## 5. 前端已完成的兼容调整

- 质量报告判断由 `passed` 改为 `valid`；
- 失败状态识别为 `invalid`；
- 展示 `confidence_level` 和 `elapsed_time`；
- 指标页可读取新增分布字段；
- 指标页使用 `/api/metrics/questions/summary` 与 `/api/metrics/experiment`，不依赖根应用未保证提供的 `/api/metrics/dashboard`；
- 阶段实验表由前端基于上述接口生成，不依赖 `/api/metrics/stage4.csv`；
- 指标面板同时展示 300 题接口基线和 184 题可用口径，可用知识点覆盖为 90 / 110；
- 主题目列表已切换到胡金燕 300 题正式基线。

## 6. 稳定性与缓存

- 所有请求透传并记录 `X-Request-ID`；
- 失败信息展示 `request_id`；
- 验证、校准和质量报告支持进程内 LRU 缓存；
- 指标页提供“预热缓存”按钮；
- 当前基线 `warning=0`、`notice=100`，Notice 不计失败率；
- 116 道回退题全部作为占位题默认过滤；
- v3.3 已补齐 100 道种子题的难度和 Bloom，但当前按 DyH v3 交接口径暂显示 `unlabeled`，等待 HJY 确认后启用。

