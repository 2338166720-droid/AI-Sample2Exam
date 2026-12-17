# MVP 生成 / 组卷 / 导出链路 Runbook v1

- 更新时间：2026-12-15
- 适用分支：`feature/dyh-mvp-wednesday`
- 对应阶段：第五周 P5（步骤 3 三级兜底、步骤 4 组卷导出、步骤 5 接口说明）
- 主生成接口：`POST /api/generation/request`（MVP 不使用 `/api/question/generate`）
- 组卷接口：`POST /api/paper/compose-preview`（前端主链路）、`POST /api/paper/compose`（严格 `ExamPaper`）
- 导出接口：`GET /api/papers/{paper_id}/export?format=json|docx`
- 冻结数据：60 道 MVP 核心题集 / 15 道 live 缓存题 / 300 题基线（116 占位、184 可用）

## 1. 环境与配置

```bash
cd c:/Projects/AI-Sample2Exam
venv/Scripts/python.exe --version   # 使用 64 位 Python 3.12 venv
```

本地配置（**均不提交**）：

- `.env`：`OPENAI_API_KEY`、`OPENAI_BASE_URL`（仅本机保存，禁止写入文档或提交）
- `config/config.yaml`：`llm.default_model`、`llm.base_url`、`llm.timeout`、`llm.max_retry`、`llm.workers`

P2.1 推荐参数（`reports/week4_mvp/llm_smoke_recommended_config_v1.json`）：

```json
{
  "workers": 4,
  "timeout": 131,
  "max_retry": 1
}
```

运行期 trace / 失败样例路径（可用环境变量覆盖）：

```text
A2E_MVP_TRACE_PATH            默认 data/runtime/mvp_generation/p5_live_generation_trace_v1.jsonl
A2E_MVP_FAILURE_PATH          默认 data/runtime/mvp_generation/p5_live_failure_samples_v1.jsonl
A2E_MVP_CACHE_PATH            默认 data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl
A2E_MVP_CACHE_TRACE_PATH      默认 data/frozen/408/mvp/demo_llm_generation_trace_v1.jsonl
```

## 2. 三级兜底链路（实际实现）

代码位置：`core/generation_fallback.py` 的 `GenerationFallback`，由
`app/main.py` 的 `POST /api/generation/request` 调用。

```text
LLM 实时生成（source=llm）
  ↓ 失败 / 超时 / JSON 解析失败 / 契约校验失败 / 有效题不足 count
LLM 预生成缓存题（source=cache，15 道 P4 冻结缓存）
  ↓ 不可用 / 约束筛选后不足 count
冻结题库可用题（source=frozen，184 道可用题）
  ↓ 仍无满足条件题目
标准失败响应（success=false, data.status=failed, data.source=null）
```

关键规则：

1. 所有层级、以及 `app/main.py` 最终写响应前，都会过滤 `is_placeholder=true`；
2. 第一级默认最多 4 路并发，要求 `count` 道题全部通过 JSON 与结构校验才采用；
3. 第一级跳过实时 LLM 的请求：`misconception_tag_ids` 非空、`question_types` 不含单选题；
4. 第二级缓存题过滤无效行、占位题，按 subject / question_types / knowledge_points /
   difficulty / misconception_tag_ids 筛选，命中题量 >= count 才按 seed 抽样；
5. 第三级调用 `FrozenQuestionBank.select_for_generation`，默认排除规则回退题和占位题；
6. 生成题固定字段：`source_type=kg_rag_generated`、`generation_status=llm_cached`、
   `validation_status=passed`、`is_placeholder=false`；来源由 `source` 与 trace 区分。

## 3. 启动与健康检查

```bash
venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8016
```

```bash
curl http://127.0.0.1:8016/health
```

预期：`status=running`，`dataset_questions=300`；题目列表默认口径 184 可用题。
前端页面 `http://127.0.0.1:8016/app/`，Swagger `http://127.0.0.1:8016/docs`。

## 4. 生成接口操作

```bash
curl -X POST http://127.0.0.1:8016/api/generation/request \
  -H "Content-Type: application/json" \
  -H "X-Request-ID: runbook-gen-001" \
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

检查返回：

- `data.source`：`llm` / `cache` / `frozen` / `null`；
- `data.mode`：`llm_live_generation` / `llm_cache_fallback` / `frozen_bank_retrieval_demo`；
- `data.selected_count == len(data.items) == len(data.question_ids)`；
- `data.items[*].is_placeholder == false`；
- `data.items[*].options` 为 4 项数组；
- `data.items[*].source` 与 `data.source` 一致；
- `GET /api/generation/{job_id}` 可查询已保存任务。

运行期 trace 字段（实时生成）：`prompt`、`raw_response`、`tokens`、
`elapsed_seconds`、`validation`、`final_question_id`、`cache_source=live`、
`used_for_response`。失败样例单独写入 failure JSONL（含 `stage`、`error`、`prompt`、
`raw_response`、`request`）。

## 5. 缓存生成与冻结数据

P3 已生成并冻结（P4 口径，不要直接修改）：

```text
data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl   15 道缓存题
data/frozen/408/mvp/demo_llm_generation_trace_v1.jsonl    15 条 trace
data/frozen/408/mvp/llm_failure_samples_v1.jsonl          0 字节（15/15 成功）
```

缓存题固定口径：25 字段（23 核心 + 2 可选误解标签），`source_type=kg_rag_generated`、
`generation_status=llm_cached`、`validation_status=passed`、`is_placeholder=false`、
`question_type=single_choice`、`year=0`、`question_number=0`。

如需重新生成（仅在 HJY 授权或另出缓存 v2 时）：

```bash
# live 生成（默认 auto；不足 10 道有效题自动回退历史试点）
venv/Scripts/python.exe scripts/generate_mvp_cache.py --mode auto --workers 4 --timeout 131 --max-retry 1

# 仅离线复现（使用历史试点题）
venv/Scripts/python.exe scripts/generate_mvp_cache.py --mode fallback
```

P2.1 冒烟脚本（验证端点时延/失败率）：

```bash
venv/Scripts/python.exe scripts/run_llm_smoke_test.py --timeout 131 --max-retry 1 --apply-config
```

注意：修改冻结 JSONL 会破坏 P4 SHA256；如需质量修复（如 `GEN-408-MVP-002/003`
语义重复），请等 HJY 出缓存 v2，不要直接改 v1。

## 6. 组卷与导出操作

### 6.1 组卷预览（前端主链路）

```bash
curl -X POST http://127.0.0.1:8016/api/paper/compose-preview \
  -H "Content-Type: application/json" \
  -d '{
    "paper_title": "408 MVP 混合模考卷",
    "total_score": 20,
    "question_count": 10,
    "subject_ratios": {"数据结构":0.25,"计算机组成原理":0.25,"操作系统":0.25,"计算机网络":0.25},
    "question_type_ratios": {"单选题":1.0},
    "difficulty_distribution": {"easy":0.3,"medium":0.5,"hard":0.2},
    "knowledge_point_ids": [],
    "year_from": 2009,
    "year_to": 2025,
    "ratio_basis": "question_count",
    "score_per_type": {"单选题":2},
    "time_limit": 30,
    "include_blind_test": false,
    "include_fallback": false,
    "seed": 42
  }'
```

返回 `data.paper_id` 后查询详情或导出。组卷默认排除 116 道占位题与规则回退题。

### 6.2 严格组卷（`ExamPaper`）

```bash
curl -X POST http://127.0.0.1:8016/api/paper/compose \
  -H "Content-Type: application/json" \
  -d '{
    "blueprint": {
      "exam_title": "408 约束组卷测试卷",
      "total_score": 16,
      "total_question_count": 8,
      "question_type_ratio": {"single_choice": 1.0},
      "knowledge_scope": [],
      "difficulty_distribution": {"easy":0.25,"medium":0.5,"hard":0.25},
      "time_limit": 30
    },
    "seed": 7,
    "paper_id": "paper-runbook-001"
  }'
```

- 不传 `question_pool` 时自动使用 184 道可用冻结题库；
- 题目池不足时返回实际题量，不伪造题目；`questions[*].options` 为字典；
- 结果保存到 `composed_papers`，可导出。

### 6.3 JSON / DOCX 导出

```bash
# JSON（含答案）
curl -L -o exam.json \
  "http://127.0.0.1:8016/api/papers/paper-runbook-001/export?format=json&include_answers=true"

# DOCX（含答案解析）
curl -L -o exam.docx \
  "http://127.0.0.1:8016/api/papers/paper-runbook-001/export?format=docx&include_answers=true&include_rubric=true"
```

- 导出前再次过滤占位题；导出记录写入 `export_artifacts` 并计入 `export_total`；
- `POST /api/papers/export` 是预留导出任务接口（支持 `json/docx/pdf` 预约）；
  实际文件下载请使用 GET 接口。

## 7. 常见故障排查

| 现象 | 排查与处理 |
|---|---|
| 生成总是 `source=frozen` 而不是 `llm` | 检查 `.env` 是否有 `OPENAI_API_KEY`、base_url 是否可达、服务日志是否有超时；检查 `data/runtime/mvp_generation/p5_live_failure_samples_v1.jsonl`；标签/非单选题请求按设计跳过 LLM |
| `source=cache` 不出现 | 请求条件过窄导致缓存匹配数不足 `count`（缓存 15 题），按设计降级 frozen；放宽条件或看 `outcome.attempts` 日志 |
| 生成 `success=false` | 三级均无结果；放宽 subject/knowledge_points/difficulty/year；确认 `is_placeholder` 不可被绕过 |
| 组卷返回 422 | 检查比例之和 1.0±0.02、`year_from <= year_to`、`question_count` 1–100（预览）/1–40（生成）、枚举值 |
| 组卷预览 `success=false` 但有 data | 题量或总分硬约束未满足，查看 `constraint_report`，调整题量/分值 |
| 严格组卷返回空 | 自定义题池全是占位题或题型不匹配；不传 `question_pool` 使用 184 可用池 |
| 导出 404 / 422 | 确认 `paper_id` 来自组卷响应且已保存；检查 `selected_items` 非空且非占位；导出用 GET 不是 POST |
| 测试卡住/很慢 | 使用 `OPENAI_API_KEY=""` 禁用本地 `.env` 的真实调用；运行 `pytest tests` 而非裸 `pytest` 避免收集队友快照目录 |
| 冻结文件哈希变化 | 检查 `.gitattributes` 为 `*.jsonl -text`，不要改动冻结缓存/trace；用 `sha256sum` 对照 `mvp_data_frozen_v1.md` |
| `generation_status` 为 `llm_cached` | P4 冻结口径不新增 `llm_generated`，实时来源看 `data.source=llm` 与运行期 trace |

## 8. 验证与回归

```bash
OPENAI_API_KEY="" venv/Scripts/python.exe -m pytest tests -q
# 当前结果：188 passed

venv/Scripts/python.exe scripts/check_mvp_baseline.py
# 当前结果：52 / 52 PASS

venv/Scripts/python.exe utils/hjy-week4/audit_baseline.py
# 当前结果：audit_passed=True

sha256sum docs/integration/hjy-week4/mvp/mvp_question_subset_v1.jsonl \
  data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl \
  data/frozen/408/mvp/demo_llm_generation_trace_v1.jsonl
```

冻结哈希基准（P4）：

```text
mvp_question_subset_v1.jsonl             a5768efcdddd4e40c4256b13d774ab678c9ca2ce752c1b7ab2358e7950a46dd1
demo_llm_generation_cache_v1.jsonl       cef03a7bd04425a07bd36723895d6fa8b06dc1c01fdcfbef93796e57122b88ec
demo_llm_generation_trace_v1.jsonl       ce514274678d877bfc99e8445ac1564bb61772aec0ae6d20be30843aa54625a6
```

## 9. 已知限制与操作注意事项

1. 实时 LLM 单题耗时较长（P2.1 平均 30.22s、p95 87.18s，推荐 timeout 131s、workers 4、max_retry 1）；端点不可用时自动降级，不影响接口返回。
2. 缓存题 `GEN-408-MVP-002` 与 `GEN-408-MVP-003` 语义重复是已知质量问题，P4 冻结版不修改；后续另出缓存 v2。
3. 15 道缓存题不并入 60 道 MVP 核心题集；组卷与题库列表默认使用 184 道可用题口径。
4. 实时 LLM tier 仅生成单选题；含 `misconception_tag_ids` 的请求跳过 LLM 用缓存/冻结题。
5. 导出 `pdf` 仅支持任务预留；实际文件导出支持 `json` 与 `docx`。
6. 所有运行期 trace/失败样例在 `data/runtime/`（gitignore）；不要提交 `.env`、`config/config.yaml`、`docs/handoff/` 或队友参考目录。
7. 任何接口、任何层级都不得向返回结果写入 `is_placeholder=true` 的题目。

