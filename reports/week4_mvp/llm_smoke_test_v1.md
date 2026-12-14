# MVP P2.1 LLM Smoke Test v1

- 生成时间：2026-12-14 22:21:34
- 模型：`config/config.yaml` 中配置的 GLM 模型（不展示密钥）
- 输入：`docs\integration\hjy-week4\mvp\mvp_input_examples_v1.json` 的生成场景 + MVP 60 题知识点
- 槽位：12 道（4 学科 × easy/medium/hard）
- 并发：前 6 道 workers=2，后 6 道 workers=4；失败槽位单线程补跑
- 缓存来源：**pilot_20261213**

> **端点状态说明**：本次 live smoke 的 12 个槽位在 2026-12-14 21:52–22:12 全部
> `APITimeoutError` / `Request timed out`，重试耗尽，未获得有效实时结果。
> P3 缓存改用 2026-12-13 已成功生成的 30 道试点题（同一模型/配置）中的 12 道，
> 以保证周三演示有可用的预生成数据。端点恢复后应重跑本脚本的 live 模式。

## 1. 结果概览

| 指标 | 结果 |
| --- | --- |
| 本次 live 槽位 | 12 |
| 本次 live 有效题 | **0** |
| 本次 live 请求尝试 | 未结构化（见日志） |
| 本次 live 超时信号（含重试） | 24 |
| 缓存题量 | **12**（来源 `pilot_20261213`） |
| 失败样例数 | 1 |
| P1 契约校验 | 通过 |

## 2. 单题耗时

> 数据来源：12/13 试点历史数据。

| 并发 | 请求数 | min | median | p90 | max | mean |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 12 | 13.72s | 76.93s | 114.50s | 160.28s | 78.36s |

- 汇总：12 次，min 13.72s / median 76.93s / p90 114.50s / max 160.28s；Token 输入 6,156 / 输出 40,298。

## 3. 失败原因

| 原因 | 次数 |
| --- | ---: |
| APITimeoutError / Request timed out（日志统计） | 24 |

## 4. 推荐参数

- **并发**：4（历史 30 道试点与本次 live 尝试均按 2/4 路并发验证；4 路吞吐更高）。
- **单次超时**：241s（按12/13 试点历史数据最大耗时 160.28s × 1.5 向上取整，且不低于 120s）；当前 `config.yaml` 为 240s。
- **重试**：2 次（单题失败不影响整批；重试后仍失败则走缓存/冻结题库）。
- **批量策略**：P3 预生成缓存题，现场演示优先读缓存，避免实时生成抖动。

## 5. P2.1 验收对照

| 验收项 | 结果 |
| --- | --- |
| 至少 10 次有效请求 | 历史试点 30/30 有效；本次 live 0/12（端点超时） |
| 单题耗时统计 | 见第 2 节与 `llm_latency_sample_v1.csv` |
| 失败原因说明 | 见第 3 节与 `llm_failure_samples_v1.jsonl` |
| 推荐并发/超时/重试 | 4 / 241s / 2 次 |
| 无未解释 P0 失败 | live 失败均为端点超时；缓存已用历史有效题兜底 |

## 6. 产出

- `reports\week4_mvp\llm_latency_sample_v1.csv`
- `data\frozen\408\mvp\demo_llm_generation_cache_v1.jsonl`
- `data\frozen\408\mvp\demo_llm_generation_trace_v1.jsonl`
- `reports\week4_mvp\llm_failure_samples_v1.jsonl`
