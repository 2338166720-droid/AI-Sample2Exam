# MVP 冻结说明 v1

更新时间：2026-12-17  
冻结分支：`feature/mvp-wednesday`  
冻结提交：`0a28f08c0c6d08dfc962a52fa9ca0f4a0d410dd1`  
远端状态：`origin/feature/mvp-wednesday = 0a28f08 feat: 支持样卷结构与自定义试卷排序`

## 1. 冻结范围

本次冻结的是远端 `origin/feature/mvp-wednesday` 当前提交，不包含本地提交
`e78b4cf fix: 允许个性化组卷低总分`。该提交只放宽 `ComposeParameters.total_score`
的最小值，并新增对应测试，属于冻结后的低分小样张修复，暂不纳入本冻结版本。

本冻结版本包含 P0–P9 的 MVP 主链路成果：

1. 样卷上传与真实解析分析链路。
2. 扫描样卷文本提取与 OCR 兜底。
3. 单选题、综合题拆分生成。
4. 当前批次人工审核。
5. approved 题混合组卷。
6. 试卷默认样卷结构排序。
7. 试卷自定义顺序保存。
8. JSON / DOCX 导出。
9. 前端五步主流程展示。

## 2. 上传核对结论

| 类型 | 状态 |
|---|---|
| 已跟踪代码与文档 | 已上传到 `origin/feature/mvp-wednesday` |
| 除低分修复外的最新提交 | 已上传 |
| 本地低分修复 `e78b4cf` | 未上传，且明确排除在本次冻结外 |
| 本地未跟踪交接包、复核包、临时目录 | 不作为冻结内容上传 |

本地工作区相对远端仅多一个低分修复提交；冻结基线 `0a28f08` 与远端一致。

本地存在 254 个未跟踪文件，主要包括：

- `.pytest-*` 测试临时目录；
- `_tmp_review/`、`_peer_handoff_review/` 本地复核目录；
- `handoff/` 本地交接包与解包目录；
- `data/generated/` 本地生成产物；
- 少量历史计划文档。

这些内容不属于本次 MVP 冻结基线。后续如需入库，应先筛选、整理版本并补 SHA256。

## 3. 核心数据快照

### 3.1 MVP 题集

文件：`docs/integration/hjy-week4/mvp/mvp_question_subset_v1.jsonl`

| 指标 | 数值 |
|---|---|
| MVP 题量 | 60 |
| 占位题 | 0 |
| 题型 | 60 道单选题 |

### 3.2 LLM 缓存题

文件：`data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl`

| 指标 | 数值 |
|---|---|
| 缓存题量 | 15 |
| 占位题 | 0 |
| 题型 | 15 道单选题 |

### 3.3 全量题库

文件：`data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl`

| 指标 | 数值 |
|---|---|
| 总题量 | 300 |
| 可用题 | 184 |
| 占位回退题 | 116 |
| 种子题 | 100 |
| KG-RAG 生成题 | 84 |
| 确定性回退题 | 116 |

全量题库 SHA256：

```text
9f24d56f40bc2b0478c8cd5fea525892b26b69902aab5f04d3a511fa8c677201  data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl
```

误解标签库 `data/frozen/408/misconception_tags/misconception_tags_v2.csv` SHA256：

```text
9abf8166ef0c7125a02b133bb3bbd756cba8417afa666a062e1a5b52739c3ea2  data/frozen/408/misconception_tags/misconception_tags_v2.csv
```

MVP 题集 SHA256：

```text
a5768efcdddd4e40c4256b13d774ab678c9ca2ce752c1b7ab2358e7950a46dd1  docs/integration/hjy-week4/mvp/mvp_question_subset_v1.jsonl
```

LLM 缓存题 SHA256：

```text
cef03a7bd04425a07bd36723895d6fa8b06dc1c01fdcfbef93796e57122b88ec  data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl
```

LLM trace SHA256：

```text
ce514274678d877bfc99e8445ac1564bb61772aec0ae6d20be30843aa54625a6  data/frozen/408/mvp/demo_llm_generation_trace_v1.jsonl
```

## 4. 已冻结接口

### 4.1 样卷分析

1. `POST /api/exams/upload`
2. `POST /api/exams/{upload_id}/analyze`
3. `GET /api/exams/{upload_id}/analysis`

支持上传后真实解析，返回稳定的 `upload_id` 与 `analysis_id`。

### 4.2 生成与审核

1. `POST /api/generation/request`
2. `GET /api/generation/{job_id}`
3. `POST /api/generation/{job_id}/review`

生成结果初始状态为 `pending_review`；只有 approved 且非占位题能进入后续组卷。

### 4.3 组卷与导出

1. `POST /api/papers/personalized-preview`
2. `GET /api/papers/{paper_id}`
3. `POST /api/papers/{paper_id}/order`
4. `GET /api/papers/{paper_id}/export`

组卷支持多个生成批次聚合，导出使用组卷时保存的 `export_items` 快照，保证预览与导出顺序一致。

## 5. 验证记录

冻结提交 `0a28f08` 对应的回归结果：

```text
pytest tests -q
234 passed, 1 warning
```

MVP 基线检查：

```text
scripts/check_mvp_baseline.py
checks : 52
pass   : 52
warn   : 0
fail   : 0
```

冻结数据审计：

```text
utils/hjy-week4/audit_baseline.py
audit_passed=True
```

前端语法检查：

```text
node --check cxj-frontend/web/app.js
PASS
```

## 6. 冻结口径与限制

1. MVP 展示口径使用 60 道 MVP 题集；缓存题 15 道只作为生成兜底候选。
2. 300 题是全量接口与统计口径，不等于对外可用题量。
3. 对外可用题量为 184；116 道确定性回退题仍标记 `is_placeholder=true`。
4. Prompt v3、15 道 `needs_fix` 题目修复、4 个 draft 标签升级尚未完成。
5. 84 道 `kg_rag_generated` 题答案分布仍偏斜，需在 P11 处理。
6. `placeholder_replacement_mapping_v2.csv` 尚未正式落库。
7. P12 全量验证报告和 P13 最终冻结报告尚未生成。

## 7. 后续工作

按 `completion_and_refinement_task_plan_v1.md` 继续：

| 阶段 | 内容 |
|---|---|
| P10 | 修复 needs_fix 题目、升级 draft 标签、完成 Prompt v3 |
| P11 | 答案分布整改、官方 mapping 落地、重生成题修复 |
| P12 | 全量验证、指标、trace、SHA256、audit |
| P13 | 最终题库、最终报告、最终冻结 |

在 P10 开始前，应以 `origin/feature/mvp-wednesday = 0a28f08` 为基线拉齐三方分支。
