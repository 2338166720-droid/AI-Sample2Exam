# DyH MVP Handoff v1

更新时间：2026-12-14  
接收人：DyH  
发布人：HJY  
分支：`feature/mvp-wednesday`

## 1. 你负责的 MVP 链路

```text
/api/generation/request
→ LLM 实时生成 / 缓存题 / 冻结题库
→ 返回可展示题目
```

不要使用 `/api/question/generate` 作为 MVP 主链路。

## 2. 输入

1. `mvp_question_subset_v1.jsonl`
2. `mvp_input_examples_v1.json`
3. `mvp_contract_hjy_to_dyh_cxj_v1.md`

## 3. 你要完成

1. LLM smoke test。
2. 预生成 10–20 道缓存题。
3. `/api/generation/request` 接入三级兜底。
4. 保留 trace、失败样例和耗时统计。

## 4. 硬性约束

1. `question_types` 使用 `["单选题"]`。
2. `include_fallback=false`。
3. `is_placeholder=true` 不返回。
4. 返回字段遵守 `mvp_contract_hjy_to_dyh_cxj_v1.md`。
5. LLM 失败时必须走缓存或冻结题库。

## 5. 交付

```text
reports/week4_mvp/llm_smoke_test_v1.md
reports/week4_mvp/llm_latency_sample_v1.csv
data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl
data/frozen/408/mvp/demo_llm_generation_trace_v1.jsonl
reports/week4_mvp/llm_pipeline_runbook_v1.md
```
