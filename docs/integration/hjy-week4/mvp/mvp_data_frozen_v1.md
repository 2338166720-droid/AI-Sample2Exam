# MVP Data Frozen v1

更新时间：2026-12-15
负责人：HJY
分支：`feature/mvp-wednesday`
冻结基线提交：`aabcf06`
DDL：2026-12-15 12:00
状态：P4 字段与数据口径冻结

## 1. 冻结范围

本版本冻结 Wednesday MVP 的数据口径与题目字段契约。冻结后，P5 / P6 只能使用以下字段名和数据文件路径，不得私自改名、增删核心字段或调整题型结构。

## 2. 数据口径

| 数据层 | 文件 | 数量 | 用途 |
|---|---|---:|---|
| MVP 核心题集 | `docs/integration/hjy-week4/mvp/mvp_question_subset_v1.jsonl` | 60 | 前端展示、筛选、详情、组卷联调 |
| LLM live 缓存题 | `data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl` | 15 | P5 生成链路的缓存兜底候选 |
| 生成 trace | `data/frozen/408/mvp/demo_llm_generation_trace_v1.jsonl` | 15 | 缓存题生成过程追溯 |
| 失败样例 | `data/frozen/408/mvp/llm_failure_samples_v1.jsonl` | 0 | 本次 live 生成 15/15 成功，空文件表示无失败样例 |

注意：

1. 60 道 MVP 核心题集不包含 15 道 live 缓存题。
2. live 缓存题只作为 P5 的演示兜底候选，不合并进核心题集。
3. 300 题是接口 / 统计基线；184 题是可用题；116 题是占位题。此口径不变。

## 3. 字段契约

MVP 缓存题字段为 25 个：

1. 23 个核心字段。
2. 2 个可选误解标签字段：`misconception_tag_id`、`misconception_tag`。

可选字段语义：

| 字段 | 冻结语义 |
|---|---|
| `misconception_tag_id` | 可选；未绑定误解标签时允许为 `null` |
| `misconception_tag` | 可选；未绑定误解标签时允许为 `null` |

生成缓存题固定口径：

| 字段 | 冻结值 |
|---|---|
| `source_type` | `kg_rag_generated` |
| `generation_status` | `llm_cached` |
| `validation_status` | `passed` |
| `is_placeholder` | `false` |
| `question_type` | `single_choice` |

P4 不新增 `llm_generated` 枚举。live 生成来源由 trace 的 `cache_source=live` 与 `prompt` / `raw_response` 追溯。

60 道 MVP 核心题集除上述 25 个字段外，还保留 4 个既有前后端兼容字段：

| 字段 | 类型 | 用途 |
|---|---|---|
| `answer_available` | bool | 标记答案是否可用 |
| `images` | list | 题目图片路径列表；可为空 |
| `shared_context_id` | string | 共享材料 ID；可为空字符串 |
| `tags` | list | 题目标签列表；可为空 |

这 4 个字段只属于核心题集兼容层；P5 生成的缓存题不需要输出它们。

## 4. P3 复核结论

缓存题复核结果：

| 检查项 | 结果 |
|---|---:|
| 缓存题数量 | 15 |
| trace 数量 | 15 |
| live 成功 trace | 15 |
| `cache_source=live` | 15 |
| attempt = 1 | 15 |
| 字段数量 | 25 |
| 四选项 | 15/15 |
| 答案合法 | 15/15 |
| 解析非空 | 15/15 |
| 占位题 | 0 |

缓存题分布：

| 维度 | 分布 |
|---|---|
| 学科 | 数据结构 6、计算机组成原理 3、操作系统 3、计算机网络 3 |
| 知识点 | KP-001 / KP-026 / KP-027 / KP-053 / KP-078 各 3 道 |
| 难度 | easy 5、medium 5、hard 5 |
| Bloom | remember 3、understand 5、apply 2、analyze 5 |
| 答案 | A 3、B 6、C 3、D 3 |

## 5. 已知质量问题

| 问题 | 结论 |
|---|---|
| `GEN-408-MVP-002` 与 `GEN-408-MVP-003` 语义重复 | 标记为 `known_quality_issue`；两者同属 KP-001，难度分别为 medium / hard，不阻塞 MVP demo |

后续如修复重复题，应另出缓存题 `v2`，不得直接修改本冻结版。

## 6. 接口口径

P5 主链路冻结为：

```text
POST /api/generation/request
```

禁止使用：

```text
POST /api/question/generate
```

原因：

1. `/api/generation/request` 已是前端和 MVP 主链路使用的接口。
2. `/api/question/generate` 是旧 `MCQuestion` 契约，选项结构与 MVP 数据不一致。

## 7. 文件指纹

以下文件均使用 LF 换行，SHA256 以仓库内文件为准：

| 文件 | SHA256 |
|---|---|
| `docs/integration/hjy-week4/mvp/mvp_question_subset_v1.jsonl` | `a5768efcdddd4e40c4256b13d774ab678c9ca2ce752c1b7ab2358e7950a46dd1` |
| `data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl` | `cef03a7bd04425a07bd36723895d6fa8b06dc1c01fdcfbef93796e57122b88ec` |
| `data/frozen/408/mvp/demo_llm_generation_trace_v1.jsonl` | `ce514274678d877bfc99e8445ac1564bb61772aec0ae6d20be30843aa54625a6` |

`.gitattributes` 已设置 `*.jsonl -text`，避免 Windows checkout 造成换行符和哈希变化。

## 8. 后续约束

1. P5 DyH 只能基于本文件的字段和路径接入 `/api/generation/request`。
2. P6 CxJ 只能展示核心题集 60 道；缓存题只能在生成链路结果中出现。
3. P5 / P6 不得把 `is_placeholder=true` 的题目返回给前端。
4. 后续如字段冲突，以本文件为准，并由 HJY 仲裁。

## 9. P4 自检记录

| 校验项 | 结果 |
|---|---|
| MVP 基线检查 | 52 / 52 PASS |
| 基线审计 | `audit_passed=True` |
| JSONL 可解析 | 通过 |
| 核心题集行数 | 60 |
| 缓存题行数 | 15 |
| trace 行数 | 15 |
| 核心题集 `question_id` 唯一 | 通过 |
| 缓存题字段与答案检查 | 通过 |
| trace 与缓存题数量一致 | 通过 |
| 冻结 JSONL 换行符 | LF |
