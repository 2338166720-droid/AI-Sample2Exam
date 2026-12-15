# MVP P5 生成接口三级兜底交接说明（DyH → CxJ）

更新时间：2026-12-15  
负责人：DyH（邓誉华）  
接收人：CxJ（陈星洁）、HJY（胡金燕）  
状态：P5 完成，可进入 P6 联调

## 1. 交付范围

本阶段按 HJY P4 冻结口径，将 `POST /api/generation/request` 从冻结题库检索演示升级为三级兜底：

```text
LLM 实时生成（source=llm）
→ LLM 预生成缓存题（source=cache）
→ 冻结题库可用题（source=frozen）
```

涉及文件：

| 文件 | 变更 |
|---|---|
| `app/main.py` | `/api/generation/request` 接入三级兜底、异常兜底、来源标识 |
| `core/generation_fallback.py` | 新增三级兜底调度器 |
| `core/week2_models.py` | `GenerationResult.source`、`QuestionDetail.source` 新增可选来源字段 |
| `tests/test_p5_generation_fallback.py` | 新增 P5 离线测试 |

### P5 接口路径冲突处理

任务计划文本提到改造 `/api/question/generate`，但 HJY P4 交接包在
`P5_交接说明_DyH.md`、`DyH_问题交接说明.md` 和
`docs/integration/hjy-week4/mvp/mvp_data_frozen_v1.md` 中明确冻结：

- MVP 主链路使用 `POST /api/generation/request`；
- 不使用 `POST /api/question/generate`（旧 `MCQuestion` 契约，选项为字典）。

因此本次改造只接入 `POST /api/generation/request`；
`/api/question/generate` 保持旧接口原状，不用于 MVP 主链路。

## 2. 接口契约

### 请求

沿用 `GenerationConstraints`，P4 固定 demo 入参见
`docs/integration/hjy-week4/mvp/mvp_input_examples_v1.json`。

### 响应

外层继续使用统一 `BaseResponse`：

```json
{
  "success": true,
  "data": {
    "job_id": "generation-...",
    "status": "completed",
    "mode": "llm_live_generation | llm_cache_fallback | frozen_bank_retrieval_demo",
    "source": "llm | cache | frozen | null",
    "items": [...],
    "selected_count": 5,
    "retrieval_mode": "tfidf_seed_rag",
    "retrieval_query": "...",
    "note": "...",
    "requested": {...},
    "question_ids": [...],
    "created_at": "..."
  },
  "msg": "...",
  "confidence": 0.5
}
```

`source` 字段说明：

1. `data.source` 标识本次结果整体来源：`llm` / `cache` / `frozen`；失败时为 `null`。
2. `data.items[*].source` 同步标识每道题来源。
3. `items` 仍为 `QuestionDetail`，原有展示字段与 P4 字段名不变；
   缓存题数据文件保持 25 字段，不把 `source` 写入冻结 JSONL。
4. 生成题（llm / cache）沿用 P4 固定口径：
   `source_type=kg_rag_generated`、`generation_status=llm_cached`、
   `validation_status=passed`、`is_placeholder=false`；
   live 与 cache 的区分由 `source` 和 trace 记录。

### 错误返回

所有层级均捕获异常，不返回 500 堆栈：

- 无可用题目或调度异常时返回标准 `BaseResponse`：
  `success=false`、`data.status=failed`、`data.selected_count=0`、
  `msg` 与 `data.note` 为可直接展示的中文原因；
- 前端可按 `payload.success` 判断状态，并读取 `payload.data.note` 展示说明。

## 3. 三级兜底规则

### 第一级：LLM 实时生成

- 使用 `utils/llm_client.llm_client.call(..., json_mode=True)` 真实调用。
- 按请求的 `knowledge_points` / `subject` / `difficulty` / `count` 构造单题 prompt，
  要求严格返回 11 个字段的 JSON（四选项 A–D、答案 A–D、解析、知识点、Bloom 等）。
- 多题默认最多 4 路并发，逐题校验 JSON 解析与结构；只有全部题目有效时才采用
  `source=llm`，否则记录失败样例并整体降级到缓存题。
- 为避免无法满足约束，以下请求跳过实时 LLM 并交由缓存/冻结题库处理：
  - `misconception_tag_ids` 非空（实时 11 字段 schema 不绑定误解标签；
    `misconception_tags` 需要由缓存/冻结题保证）；
  - `question_types` 不含单选题（当前实时 LLM 生成单选题）。
- 每道实时生成题都会写入 trace 文件，至少包含：
  `prompt`、`raw_response`、`tokens`、`elapsed_seconds`、`validation`、
  `final_question_id`、`cache_source=live`、`used_for_response`。
- 失败样例单独落盘（含请求摘要、错误、校验问题、prompt、raw_response）。

### 第二级：预生成缓存题

- 数据源：`data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl`（15 道 live 缓存题，P4 冻结版，不修改、不合并进 60 道核心题集）。
- 过滤条件：
  - 永远排除 `is_placeholder=true`；
  - 排除 `validation_status!=passed`、字段不完整、选项非 A–D 四选项的异常行；
  - 按请求的 `subject`、`question_types`、`knowledge_points`、`difficulty`、
    `misconception_tag_ids`、年份范围（生成题 year=0 不参与年份过滤）筛选。
- 满足条件的缓存题数量达到 `count` 时，按 `seed`（未提供则随机）抽样返回；
  不足 `count` 或缓存不可用时整体降级到冻结题库。
- 缓存题响应会附带对应 `demo_llm_generation_trace_v1.jsonl` 的 trace。

### 第三级：冻结题库

- 使用 `FrozenQuestionBank.select_for_generation` 做约束筛选与检索；
- 300 题基线中 116 道占位题全部排除，只使用 184 道可用题；
- 默认排除 `kg_rag_deterministic_fallback`（除非请求 `include_fallback=true`）；
- 按请求约束返回最多 `count` 道题；无结果时返回标准失败信息。

### 接口层最终防线

`app/main.py` 在写入 `GenerationResult` 前再次过滤 `item.is_placeholder`，
确保任何层级都不会把占位题返回给前端。

## 4. Trace 与失败样例落盘

P3 冻结文件（`data/frozen/408/mvp/*`）保持 P4 原样，不写入 P5 运行期数据。
P5 实时生成运行期文件默认路径：

```text
data/runtime/mvp_generation/p5_live_generation_trace_v1.jsonl
data/runtime/mvp_generation/p5_live_failure_samples_v1.jsonl
```

可通过环境变量覆盖，便于测试隔离：

```text
A2E_MVP_TRACE_PATH
A2E_MVP_FAILURE_PATH
A2E_MVP_CACHE_PATH
A2E_MVP_CACHE_TRACE_PATH
```

`data/runtime/` 已在 `.gitignore` 中，不提交运行期 trace/失败样例。

## 5. 自检结果

| 检查项 | 结果 |
|---|---|
| P5 离线测试 `tests/test_p5_generation_fallback.py` | 5 passed |
| 全量离线测试 `OPENAI_API_KEY="" python -m pytest tests -q` | 176 passed |
| P0 基准确认 `scripts/check_mvp_baseline.py` | 52 / 52 PASS |
| 基线审计 `utils/hjy-week4/audit_baseline.py` | `audit_passed=True` |
| 真实 LLM 单题自检（KP-001 / medium / count=1） | `source=llm`，1 道题，4 选项，答案 B，`validation_status=passed`，`is_placeholder=false` |
| 离线 LLM 失败 → 缓存自检（count=5） | `source=cache`，5 道，无占位题 |
| 离线缓存不足 → 冻结题库自检（KP-001 / medium / count=5） | `source=frozen`，5 道，无占位题 |
| 误解标签请求自检（MIS-DS-006） | `source=frozen`，标签命中，无占位题 |
| 无满足条件请求 | `source=null`，`status=failed`，返回标准中文提示 |
| 冻结文件 SHA256 | 与 P4 `mvp_data_frozen_v1.md` 一致 |

说明：全量测试与离线兜底自检通过 `OPENAI_API_KEY=""` 关闭真实密钥调用；
真实 LLM 单题自检使用本机 `.env` 配置执行，不提交任何密钥或本地配置。

## 6. 联调命令

启动服务后调用主生成接口：

```bash
curl -X POST http://127.0.0.1:8016/api/generation/request \
  -H "Content-Type: application/json" \
  -d '{
    "subject": null,
    "question_types": ["单选题"],
    "knowledge_points": ["KP-001"],
    "difficulty": "medium",
    "misconception_tag_ids": [],
    "year_from": 2009,
    "year_to": 2025,
    "count": 5,
    "include_blind_test": false,
    "include_fallback": false,
    "seed": 42
  }'
```

运行测试：

```bash
OPENAI_API_KEY="" venv/Scripts/python.exe -m pytest tests -q
venv/Scripts/python.exe scripts/check_mvp_baseline.py
```

## 7. 已知限制与注意事项

1. 15 道缓存题仍保留已知质量问题：`GEN-408-MVP-002` 与 `GEN-408-MVP-003`
   语义重复；按 HJY 要求不修改冻结 v1，后续如需修复另出缓存题 v2。
2. 实时 LLM 生成受端点时延影响；性能参数沿用 P2.1 推荐配置
   （workers=4、timeout=131s、max_retry=1）。
3. `retrieval_mode` 继续返回 RAG 检索模式（如 `tfidf_seed_rag`），以兼容现有前端；
   生成来源以 `source` 为准。
4. 缓存题仅在满足当前约束且数量足够时使用；条件过窄时按规则降级到冻结题库。
5. 任何层级的返回结果都不包含 `is_placeholder=true` 的题目。
