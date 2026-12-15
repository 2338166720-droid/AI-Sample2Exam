# DyH 对 HJY P4 交接包的初步对齐记录 v1

更新时间：2026-12-15  
负责人：DyH（邓誉华）  
来源交接包：`hjy_p4_20261215/`  
目标：P5 开工前完成字段、数据、接口与文档口径对齐

## 1. P4 交接包校验

- 交接包内 `SHA256SUMS.txt` 全部校验通过。
- 来源交接包中冻结文件与当前仓库文件哈希一致：

| 文件 | 哈希 | 状态 |
|---|---|---|
| `docs/integration/hjy-week4/mvp/mvp_question_subset_v1.jsonl` | `a5768efc...a46dd1` | 一致 |
| `data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl` | `cef03a7b...b88ec` | 一致 |
| `data/frozen/408/mvp/demo_llm_generation_trace_v1.jsonl` | `ce514274...25a6` | 一致 |
| `data/frozen/408/mvp/llm_failure_samples_v1.jsonl` | 空文件（0 字节） | 一致 |

15 道缓存题与 15 条 trace 未做任何修改，保持 P4 冻结版本。

## 2. 已完成的仓库对齐

1. 更新 `docs/integration/hjy-week4/mvp/mvp_contract_hjy_to_dyh_cxj_v1.md` 为 P4 冻结版：
   - 状态更新为“P4 字段契约冻结”；
   - 补充 live 缓存题与 trace 路径、25 字段口径、2 个可选误解标签字段、4 个核心题集兼容字段；
   - 明确 `source_type=kg_rag_generated`、`generation_status=llm_cached`、不新增 `llm_generated`；
   - 明确 P5 主链路为 `POST /api/generation/request`，不使用 `/api/question/generate`。
2. 同步 P4 相关文档到仓库：
   - `docs/integration/hjy-week4/mvp/mvp_data_frozen_v1.md`
   - `docs/integration/hjy-week4/mvp/frontend_static_check_v1.md`
   - `docs/integration/hjy-week4/mvp/mvp_p2_p3_handoff_v1.md`
3. 更新 `docs/integration/hjy-week4/mvp/README.md` 当前状态为 P4 完成、P5 / P6 可开工。
4. 新增仓库根目录 `.gitattributes`：

```gitattributes
*.jsonl -text
```

用于避免 Windows 检出时改变冻结 JSONL 的换行符和 SHA256。

## 3. 对 HJY 4 个问题答复的落地情况

| # | HJY 结论 | DyH 当前状态 |
|---|---|---|
| 1 | 15 道 live 缓存题可用 | 15 / 15 字段校验通过，trace 15 / 15 `cache_source=live` |
| 2 | `misconception_tag_id` / `misconception_tag` 保留为可选字段，可为 `null` | live 缓存题当前 15 道均为 `null, null`，符合冻结口径 |
| 3 | 不新增 `llm_generated`；沿用 `source_type=kg_rag_generated`、`generation_status=llm_cached` | 15 / 15 已符合 |
| 4 | P5 使用 `POST /api/generation/request` | 已确认，P5 按该接口实施；不再使用 `/api/question/generate` |

## 4. 已知问题处理

| 问题 | 处理 |
|---|---|
| `GEN-408-MVP-002` 与 `GEN-408-MVP-003` 语义重复 | 按 HJY 要求保留为 `known_quality_issue`，不修改 P4 冻结缓存；如后续需要修复，另出缓存题 `v2` |
| `.gitattributes` 缺失 | 已新增 `*.jsonl -text` |
| P5 接口路径文档冲突 | 已由 HJY P4 交接明确为 `/api/generation/request`，冲突已解决 |

## 5. 对齐后验证

| 校验 | 结果 |
|---|---|
| `venv/Scripts/python.exe utils/hjy-week4/audit_baseline.py` | `audit_passed=True` |
| `venv/Scripts/python.exe scripts/check_mvp_baseline.py` | 52 / 52 PASS |
| P4 交接包 `SHA256SUMS.txt` | 全部 OK |
| 冻结 JSONL 哈希 | 与 `mvp_data_frozen_v1.md` 一致 |

## 6. P5 开工约束

1. 只基于 P4 冻结字段与路径接入 `POST /api/generation/request`。
2. 顺序：LLM 实时生成 → 15 道缓存题 → 184 道冻结可用题库。
3. 缓存题不合并进 60 道核心题集。
4. 所有返回必须过滤 `is_placeholder=true`，并满足 `validation_status=passed`。
5. 每道新生成题保留可追溯 trace（至少 `prompt`、`raw_response`）；失败样例单独落盘。
