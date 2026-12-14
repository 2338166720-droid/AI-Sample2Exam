# 第四周阶段实验表说明

更新时间：2026-12-13

## 获取方式

根应用当前不保证提供旧的 CSV 路由。前端指标页会并行读取：

```text
GET /api/metrics/questions/summary
GET /api/metrics/experiment
GET /api/generated-questions?page=1&page_size=100&include_fallback=false
```

然后在浏览器内生成 `stage4-experiment-results.csv`。在“指标面板”点击“导出阶段实验表”即可下载，不依赖 `GET /api/metrics/stage4.csv`。

2026-12-09 的初始快照保存在 `stage4-experiment-results_v1.csv`。当前实际导出和盲评样本仍为 0，因此对应指标保留为 `pending`，不填模拟值。

## 字段

| 字段 | 含义 |
|---|---|
| `indicator_id` | 稳定指标编号 |
| `indicator` | 中文指标名称 |
| `value` | 当前值 |
| `target` | 一期目标或判断条件 |
| `status` | `pass`、`review`、`pending`、`recorded` |
| `source` | 数据来源 |

## 当前自动指标

- `DATA-01`—`DATA-03`：题库规模、生成题数量和知识点覆盖；
- `QUAL-01`—`QUAL-04`：自动验证、生成请求、教师批准和图片资源；
- `PAPER-01`—`PAPER-03`：组卷数量、最近试卷覆盖和实际导出；
- `HUMAN-01`—`HUMAN-07`：盲评样本数、五项均值和建议接受比例。

## 使用原则

- 该表用于阶段复盘，不替代正式论文实验统计。
- 自动指标可以实时更新；人工指标必须基于真实盲评记录。
- 盲评样本不足时保留 `pending`，不得用默认分数补齐。
- 报告必须同时写明样本量、采集日期和缺失项。
- 任何修改评分口径的操作都要在新版本中记录，不能静默覆盖历史数据。

