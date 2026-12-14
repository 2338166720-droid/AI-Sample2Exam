# MVP LLM 生成链路 Runbook v1

- 生成时间：2026-12-15 01:16
- 缓存题：15 道（`data\frozen\408\mvp\demo_llm_generation_cache_v1.jsonl`）
- 缓存来源：`live`（2026-12-15 端点恢复后实时生成，15/15 成功）
- 生成脚本：`scripts/generate_mvp_cache.py`
- 主链路：`POST /api/generation/request`（MVP 不使用 `/api/question/generate`）

## 1. 三级兜底

```text
LLM 实时生成 → LLM 缓存题 → 冻结题库（184 可用题）
```

1. **LLM 实时生成**：超时/失败/验证不通过时降级，不阻塞请求。
2. **LLM 缓存题**：读取 `demo_llm_generation_cache_v1.jsonl`，按知识点/难度筛选。
3. **冻结题库**：读取 184 道可用题，永远过滤 `is_placeholder=true`。

所有层级返回前都必须满足：

- `validation_status=passed`；
- `is_placeholder=false`；
- `options` 为 4 元素数组；
- 字段符合 `mvp_contract_hjy_to_dyh_cxj_v1.md`。

## 2. 缓存题字段

缓存题按 P1 契约输出：`question_id`/`id`、`stem_text`/`stem`、`options` 数组、
`answer`、`explanation_text`/`analysis`、`primary_kp_id`/`primary_kp_name`、
`knowledge_points`、`difficulty_level`、`bloom_level`、`source_type=kg_rag_generated`、
`generation_status=llm_cached`、`validation_status=passed`、`is_placeholder=false`。

> `source_type` 保持契约允许的 `kg_rag_generated`；真实来源由
> `generation_status=llm_cached` 与 trace 中的 `prompt`/`raw_response` 追溯。

## 3. 接入伪代码

```python
def generate_with_fallback(constraints):
    if llm_available():
        rows = llm_generate(constraints)  # 超时/失败抛异常
        rows = [row for row in rows if row['validation_status'] == 'passed']
        if rows:
            return rows
    rows = read_cache(constraints)          # demo_llm_generation_cache_v1.jsonl
    if rows:
        return rows
    return frozen_bank_query(constraints)   # 184 可用题，过滤占位题
```

## 4. 运行与复现

```bash
# live 生成（默认 auto；有效题少于 10 道自动回退历史试点题）
venv/Scripts/python.exe scripts/generate_mvp_cache.py --mode auto --workers 4 --timeout 131 --max-retry 1

# 仅在端点不可用或需要离线复现时使用历史试点兜底
venv/Scripts/python.exe scripts/generate_mvp_cache.py --mode fallback
```

## 5. 已知限制

1. P3 缓存题是演示候选，不是 HJY P4 最终冻结数据。
2. 缓存题 `year=0`、`question_number=0`，前端按生成题展示。
3. 三级兜底尚未接入 `/api/generation/request` 代码，P5 按本 Runbook 实现。
4. 缓存题答案正确性仍需人工抽检；自动验证只覆盖结构与规则。
