# Week 4 MVP P2/P3 Handoff v1

更新时间：2026-12-15
发布人：HJY
当前分支：`feature/mvp-wednesday`
当前提交：`aabcf06`
适用对象：DyH、CxJ

## 1. 当前状态

P0、P1、P2.1、P2.2、P3 已完成；P4 数据与字段冻结由 HJY 执行。

### P0 采用的更合理路径

当前开发不从 `feature/hjy-data` 直接开新分支，而是从更接近可运行系统的分支创建：

```text
origin/feature/cxj-week4 → feature/mvp-wednesday
```

原因：

1. 它已经包含较完整的后端与前端集成内容。
2. 相比 `feature/hjy-data` 更适合作为 MVP 起点。
3. 后续 DyH 的 LLM 改动按需合入本分支，避免反复跨分支漂移。

### 当前基线

| 项目 | 数值 |
|---|---:|
| 总题量 | 300 |
| 占位题 | 116 |
| 可用题 | 184 |
| MVP 冻结题集 | 60 |

MVP 冻结题集来源：

```text
docs/integration/hjy-week4/mvp/mvp_question_subset_v1.jsonl
```

该题集：

1. 60 道，`question_id` 唯一。
2. 全部 `is_placeholder=false`。
3. 全部 `validation_status=passed`。
4. 四门课各 15 道。
5. 字段完整，可直接作为前端与生成链路对齐基准。

## 2. 权威输入文件

请只使用以下文件作为 P2/P3 输入，不要回看旧计划或旧接口文档。

| 文件 | 用途 |
|---|---|
| `docs/integration/hjy-week4/mvp/mvp_baseline_decision_v1.md` | MVP 基线与责任边界 |
| `docs/integration/hjy-week4/mvp/mvp_contract_hjy_to_dyh_cxj_v1.md` | 当前字段与接口契约 |
| `docs/integration/hjy-week4/mvp/mvp_question_subset_v1.jsonl` | 60 道 MVP 冻结题集 |
| `docs/integration/hjy-week4/mvp/mvp_input_examples_v1.json` | 固定 demo 输入 |
| `docs/integration/hjy-week4/mvp/mvp_data_check_report_v1.md` | 数据自检报告 |

注意：

1. 当前主生成链路是 `/api/generation/request`。
2. `/api/question/generate` 是旧接口，MVP 不使用。
3. 不要自行修改字段名或契约。
4. 字段冲突或接口不一致，先反馈 HJY 仲裁。

## 3. 任务总顺序

```text
P1 已完成
→ P2.1 DyH LLM smoke test
→ P2.2 CxJ 前端静态联调
→ P3 DyH 预生成缓存题
→ P4 HJY 最终冻结数据
```

其中：

1. P2.1 与 P2.2 可以并行。
2. P3 必须等 P2.1 完成后开始。
3. P3 的缓存题格式必须遵守 P1 契约。

## 4. P2.1：DyH LLM smoke test

DDL：2026-12-14 20:00
负责人：DyH
前置：P1 已完成

### 目标

在不进入正式接入前，先确认 LLM 链路是否稳定、延迟是否可控、失败率是否可接受。

### 要完成

1. 使用 `mvp_input_examples_v1.json` 中的生成示例跑 LLM。
2. 统计单题生成耗时。
3. 统计超时率、失败率。
4. 测试并发 2–4。
5. 确认建议超时时间与重试次数。

### 交付文件

```text
reports/week4_mvp/llm_smoke_test_v1.md
reports/week4_mvp/llm_latency_sample_v1.csv
```

### 验收标准

1. 至少完成 10 次有效请求。
2. 有单题耗时统计。
3. 有失败原因说明。
4. 给出推荐并发、超时、重试参数。
5. 没有未解释的 P0 级失败。

## 5. P2.2：CxJ 前端静态联调

DDL：2026-12-14 22:00
负责人：CxJ
前置：P1 已完成

### 目标

让前端能够稳定读取 MVP 题集，并具备列表、详情、筛选和空数据兜底。

### 要完成

1. 前端读取 `mvp_question_subset_v1.jsonl`。
2. 展示题目列表。
3. 展示题目详情。
4. 支持知识点、难度、Bloom、题型筛选。
5. 处理空数据、字段缺失、接口失败等兜底状态。

### 交付文件

```text
docs/integration/hjy-week4/mvp/frontend_static_check_v1.md
```

### 验收标准

1. 前端至少能展示 60 道题。
2. 不出现 `is_placeholder=true`。
3. 题干、选项、答案、解析、知识点、难度、Bloom 均能正常显示。
4. 筛选结果与数据一致。
5. 空数据或异常输入时页面不崩。

## 6. P3：DyH 预生成缓存题

DDL：2026-12-14 23:00
负责人：DyH
前置：P2.1 已完成

### 目标

在正式接入 LLM 之前，先把可演示的生成题落盘，避免周三现场实时生成导致超时或失败。

### 要完成

1. 预生成 10–20 道 MVP 题。
2. 生成结果写入缓存文件。
3. 每道题保留生成 trace。
4. 单独记录失败样例。
5. 字段格式与 P1 契约保持一致。

### 交付文件

```text
data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl
data/frozen/408/mvp/demo_llm_generation_trace_v1.jsonl
reports/week4_mvp/llm_failure_samples_v1.jsonl
```

### 验收标准

1. 缓存题数量为 10–20 道。
2. 每道题都有题干、四选项、答案、解析。
3. 每道题都有知识点、难度、Bloom、来源。
4. 每道题都有可追溯 trace。
5. `is_placeholder=true` 不得出现在缓存题中。
6. 字段与 `mvp_contract_hjy_to_dyh_cxj_v1.md` 一致。

## 7. 协作与仲裁

1. DyH 负责 LLM smoke test 和缓存题。
2. CxJ 负责前端静态联调。
3. HJY 负责字段契约、数据冻结和冲突仲裁。
4. 如果发现字段缺失、接口不一致或数据异常，不要私自改字段。
5. blocker 请直接反馈 HJY，由 HJY 决定是否调整契约或数据。

## 8. 常见禁止事项

1. 不要把 300 题全部当作可用题。
2. 不要展示 `is_placeholder=true`。
3. 不要使用 `/api/question/generate` 作为 MVP 主链路。
4. 不要把 P3 缓存题当作已经通过验收的最终数据。
5. 不要在 P2/P3 阶段重构成品架构。
6. 不要绕过契约自行新增字段。

## 9. 完成后动作

完成后请分别提交：

1. DyH：LLM smoke test 和缓存题产物。
2. CxJ：前端静态联调记录和自检报告。

HJY 会根据结果进入 P4 最终冻结数据。
