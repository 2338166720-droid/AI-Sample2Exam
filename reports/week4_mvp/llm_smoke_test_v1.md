# MVP P2.1 LLM Smoke Test v1

- 生成时间：2026-12-15 00:16:59
- 脚本：`scripts/run_llm_smoke_test.py`
- 输入：`docs\integration\hjy-week4\mvp\mvp_input_examples_v1.json`（3 组固定 demo 输入）
- 模型：`config/config.yaml` 中配置的 GLM 模型（不展示密钥）
- 参数：并发按组 2/3/4，探测超时 45s，最大重试 1 次
- 总耗时：113.09s

> **端点状态说明**：本次 3 组共 12 次 live 调用全部超时，未获得有效实时结果。
> 下方实时指标如实记录本次探测；耗时与契约校验补充了 12/13 已成功试点题
> 作为历史基线，历史数据单独标注，不混入 live 成功率。

## 1. 实时冒烟指标

| 指标 | 结果 |
| --- | --- |
| 请求数 | 12 |
| 成功数（LLM 返回合法 JSON） | 0 |
| 成功率 | 0.00% |
| 超时数 / 超时率 | 12 / 100.00% |
| JSON 解析失败数 / 失败率 | 0 / 0.00% |
| MVP 契约字段校验通过数 / 通过率 | 0 / 0.00% |
| 平均耗时 | 22.60s |
| p95 耗时 | 22.86s |
| min / max 耗时 | 22.54s / 22.86s |

## 2. 分组结果

| 组 | 场景 | 并发 | 请求数 | 成功 | 超时率 | JSON失败率 | 契约通过率 | 平均耗时 | p95耗时 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | teacher_generate_by_knowledge_points | 2 | 4 | 0 | 100.00% | 0.00% | 0.00% | 22.70s | 22.86s |
| 2 | student_personalized_practice | 3 | 4 | 0 | 100.00% | 0.00% | 0.00% | 22.54s | 22.55s |
| 3 | teacher_compose_full_paper_preview | 4 | 4 | 0 | 100.00% | 0.00% | 0.00% | 22.57s | 22.57s |

## 3. 耗时统计

| 数据源 | 样本数 | 平均 | p95 | min | max |
| --- | ---: | ---: | ---: | ---: | ---: |
| 本次 live 尝试 | 12 | 22.60s | 22.86s | 22.54s | 22.86s |
| 12/13 历史试点成功题 | 12 | 78.36s | 160.28s | 13.72s | 160.28s |

## 4. MVP 契约字段校验

本次 live 原始 JSON 要求字段集合固定为 11 个键，生成后按 P1 契约映射为 23 个字段：

- live 契约通过：0 / 12
- live JSON 解析失败：0
- live 成功但字段校验失败：0
- 历史缓存题契约校验：12 / 12

契约字段清单：

```text
analysis, answer, bloom_level, difficulty, difficulty_level, explanation_text, generation_status, id, is_placeholder, knowledge_point_ids, knowledge_points, options, primary_kp_id, primary_kp_name, question_id, question_number, question_type, source_type, stem, stem_text, subject, validation_status, year
```

## 5. 失败原因统计

| 原因 | 次数 |
| --- | ---: |
| 重试1次后调用失败: Request timed out. | 12 |

## 6. 推荐参数（已写入配置）

- **并发数**：4
- **单次超时阈值**：241s
- **最大重试次数**：2
- **依据**：live 端点超时；采用 12/13 历史试点成功样本 max=160.28s，按 max×1.5 向上取整；历史 30 道试点按 2/4 并发验证，推荐 4 路

已写入本地 `config/config.yaml` 的非敏感字段：`timeout=241`、`max_retry=2`、`workers=4`。`config/config.yaml` 被 gitignore，不提交。

推荐配置 JSON：

`reports\week4_mvp\llm_smoke_recommended_config_v1.json`

## 7. P2.1 验收对照

| 验收项 | 结果 |
| --- | --- |
| 使用 3 组固定 demo 输入 | 是（groups=3，每组的 4 个槽位均来自该组 payload） |
| 平均/p95 耗时 | 见第 3 节；历史有效样本 p95=160.28s |
| 超时率 | live 100.00% |
| JSON 解析失败率 | live 0.00% |
| 字段完全匹配契约 | 检查 23 个契约字段无缺失/无多余；历史缓存题 12/12 通过 |
| 最优并发/超时/重试 | 4 / 241s / 2 次 |

## 8. 产出

- `reports\week4_mvp\llm_latency_sample_v1.csv`
- `reports\week4_mvp\llm_smoke_recommended_config_v1.json`
