# MVP P2.1 LLM Smoke Test v1

- 生成时间：2026-12-15 01:08:57
- 脚本：`scripts/run_llm_smoke_test.py`
- 输入：`docs\integration\hjy-week4\mvp\mvp_input_examples_v1.json`（3 组固定 demo 输入）
- 模型：`config/config.yaml` 中配置的 GLM 模型（不展示密钥）
- 参数：并发按组 2/3/4，探测超时 120s，最大重试 2 次
- 总耗时：204.56s

## 1. 实时冒烟指标

| 指标 | 结果 |
| --- | --- |
| 请求数 | 12 |
| 成功数（LLM 返回合法 JSON） | 12 |
| 成功率 | 100.00% |
| 超时数 / 超时率 | 0 / 0.00% |
| JSON 解析失败数 / 失败率 | 0 / 0.00% |
| MVP 契约字段校验通过数 / 通过率 | 12 / 100.00% |
| 平均耗时 | 30.22s |
| p95 耗时 | 87.18s |
| min / max 耗时 | 15.87s / 87.18s |

## 2. 分组结果

| 组 | 场景 | 并发 | 请求数 | 成功 | 超时率 | JSON失败率 | 契约通过率 | 平均耗时 | p95耗时 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | teacher_generate_by_knowledge_points | 2 | 4 | 4 | 0.00% | 0.00% | 100.00% | 20.50s | 23.66s |
| 2 | student_personalized_practice | 3 | 4 | 4 | 0.00% | 0.00% | 100.00% | 34.59s | 60.15s |
| 3 | teacher_compose_full_paper_preview | 4 | 4 | 4 | 0.00% | 0.00% | 100.00% | 35.55s | 87.18s |

## 3. 耗时统计

| 数据源 | 样本数 | 平均 | p95 | min | max |
| --- | ---: | ---: | ---: | ---: | ---: |
| 本次 live 尝试 | 12 | 30.22s | 87.18s | 15.87s | 87.18s |
| 12/13 历史试点成功题 | 15 | 73.84s | 160.28s | 13.72s | 160.28s |

## 4. MVP 契约字段校验

本次 live 原始 JSON 要求字段集合固定为 11 个键，生成后按 P1 契约映射为 23 个字段：

- live 契约通过：12 / 12
- live JSON 解析失败：0
- live 成功但字段校验失败：0
- 历史缓存题契约校验：15 / 15

契约字段清单：

```text
analysis, answer, bloom_level, difficulty, difficulty_level, explanation_text, generation_status, id, is_placeholder, knowledge_point_ids, knowledge_points, options, primary_kp_id, primary_kp_name, question_id, question_number, question_type, source_type, stem, stem_text, subject, validation_status, year
```

## 5. 失败原因统计

| 原因 | 次数 |
| --- | ---: |
| 无 | 0 |

## 6. 推荐参数（已写入配置）

- **并发数**：4
- **单次超时阈值**：131s
- **最大重试次数**：1
- **依据**：本次 live 成功样本 max=87.18s，按 max×1.5 且不低于 120s 计算

已写入本地 `config/config.yaml` 的非敏感字段：`timeout=131`、`max_retry=1`、`workers=4`。`config/config.yaml` 被 gitignore，不提交。

推荐配置 JSON：

`reports\week4_mvp\llm_smoke_recommended_config_v1.json`

## 7. P2.1 验收对照

| 验收项 | 结果 |
| --- | --- |
| 使用 3 组固定 demo 输入 | 是（groups=3，每组的 4 个槽位均来自该组 payload） |
| 平均/p95 耗时 | 见第 3 节；历史有效样本 p95=160.28s |
| 超时率 | live 0.00% |
| JSON 解析失败率 | live 0.00% |
| 字段完全匹配契约 | 检查 23 个契约字段无缺失/无多余；历史缓存题 15/15 通过 |
| 最优并发/超时/重试 | 4 / 131s / 1 次 |

## 8. 产出

- `reports\week4_mvp\llm_latency_sample_v1.csv`
- `reports\week4_mvp\llm_smoke_recommended_config_v1.json`
