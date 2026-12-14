# Demo v1 运行指引

- 版本：v1（第四周步骤 6）
- 更新时间：2026-12-14
- 适用分支：`feature/dyh-llm`
- 目标：本地一键跑通「题目输入 → 自动验证 → IRT 校准 → 审核标记 → 组卷 → 指标统计」，并作为全团队联调基线。

---

## 1. 环境准备

```bash
# 仓库根目录；Windows Git Bash
venv/Scripts/python.exe --version    # 应为 64 位 Python 3.12
venv/Scripts/python.exe -m pip install -r requirements.txt
```

- `config/config.yaml` 与 `.env` 已被 gitignore，LLM 出题需要本地自备；本 Demo 的验证、校准、组卷、指标链路**不依赖 LLM**。
- 运行数据默认写入 `data/runtime/week2.sqlite3`，可用环境变量 `A2E_RUNTIME_DB` 指定隔离库。

---

## 2. 启动服务

```bash
venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

| 入口 | 地址 |
|---|---|
| Swagger | http://127.0.0.1:8000/docs |
| 前端页面 | http://127.0.0.1:8000/app/ |
| 健康检查 | http://127.0.0.1:8000/health |

---

## 3. 一键全链路自测

```bash
venv/Scripts/python.exe scripts/run_demo_v1_e2e.py
```

脚本用 FastAPI `TestClient` 在进程内完成：

1. 读取 v3.3 可用题库（排除 116 道占位题）取 10 道题；
2. `POST /api/question/validate` 单题验证；
3. `POST /api/quality/report/batch` 批量验证 + IRT 校准 + 审核标记；
4. `POST /api/questions/{id}/review` 模拟教师审核（2 通过 / 1 拒绝）；
5. `POST /api/paper/compose` 组卷，严格校验 `ExamPaper`；
6. 调用 `dashboard / experiment / questions/summary / stage4.csv` 指标接口；
7. 逐项断言并输出报告。

产出：

- `reports/demo_v1_e2e_self_check.md`：接口调用记录、耗时、断言结果；
- `data/runtime/week4/demo_v1_e2e.json`：完整原始结果（gitignore）；
- 隔离运行库 `data/runtime/week4/demo_v1_e2e.sqlite3`（每次运行前重建）。

最近一次基线（10 题）：

| 指标 | 结果 |
|---|---:|
| 质量报告通过 | 10 / 10 valid |
| 平均综合置信度 | 0.9121 |
| 批量耗时 | 4.82s（IRT 2PL 10 题） |
| 单题均摊 | 0.48s |
| 组卷 | 10 题 / 20 分 / 覆盖率 1.0 |
| 断言 | 21 / 21 通过 |

---

## 4. 按 Swagger 走一遍

以下请求均可在 `/docs` 中直接调试，字段与 `core/api_models.py` 一致。

1. `GET /health`：确认 `dataset_questions=300`、`blind_test_total=0`。
2. `GET /api/questions?page=1&page_size=10`：默认返回 184 道可用题；`include_fallback=true` 返回 300。
3. `POST /api/question/validate`：

```json
{
  "question": {
    "question_id": "DEMO-001",
    "question_type": "single_choice",
    "stem": "以下哪种数据结构是先进先出？",
    "options": {"A": "栈", "B": "队列", "C": "链表", "D": "树"},
    "answer": "B",
    "knowledge_point": "队列的定义与操作",
    "difficulty": "medium",
    "analysis": "队列先进先出；栈后进先出。"
  }
}
```

4. `POST /api/quality/report/batch`：请求体 `{"questions": [MCQuestion, ...], "use_cache": false}`，返回每题 `review_status`（`valid` / `pending_review` / `invalid`）、`combined_confidence`、`validation_report`、`difficulty_params`。
5. `POST /api/question/calibrate`：单独做 IRT 2PL 校准。
6. `POST /api/paper/compose`：请求体 `{question_pool, blueprint, seed?, paper_id?}`，返回严格 `ExamPaper`。
7. `GET /api/metrics/dashboard`：质量报告数、状态分布、平均置信度、失败分类、审核进度、组卷数、最近试卷。
8. `GET /api/metrics/stage4.csv`：第四周阶段实验表（CSV 下载）。

---

## 5. 数据与状态口径

| 口径 | 数量 | 说明 |
|---|---:|---|
| 接口 / 校验基线 | 300 | 含 116 道占位题 |
| 前端默认可用题 | 184 | 100 种子 + 84 生成 |
| 占位回退题 | 116 | `is_placeholder=true`，默认过滤 |
| MVP 展示题集 | 60 | `mvp_only=true`，4 科各 15 道 |

MVP 查询：

```text
GET /api/questions?mvp_only=true
GET /api/questions/facets?mvp_only=true
GET /api/questions/{question_id}?mvp_only=true
```

- `mvp_only=true` 只返回 `docs/integration/hjy-week4/mvp/mvp_question_subset_v1.jsonl` 中的 60 道题；
- 支持 `difficulty`、`bloom_level` 筛选，`facets` 返回 `difficulty_levels` / `bloom_levels`；
- 100 道种子题的难度 / Bloom 已按 v3.3 标签返回（不再显示 `unlabeled`）。

P3 预生成缓存题：

```text
data/frozen/408/mvp/demo_llm_generation_cache_v1.jsonl
data/frozen/408/mvp/demo_llm_generation_trace_v1.jsonl
reports/week4_mvp/llm_failure_samples_v1.jsonl
reports/week4_mvp/llm_pipeline_runbook_v1.md
```

- 缓存题按 P1 契约输出，`is_placeholder=false`、`validation_status=passed`；
- LLM 实时生成失败时按「实时生成 → 缓存题 → 冻结题库」三级兜底；
- 当前缓存来自 2026-12-13 已成功试点题（12 道）；2026-12-14 晚间 LLM 端点超时，live smoke 需在端点恢复后重跑。

三套状态字段不要混用：

| 字段 | 取值 | 来源 |
|---|---|---|
| 题库 `validation_status` | `passed` / `pending` | v3.3 基线数据 |
| `ValidationReport.validation_status` | `valid` / `invalid` | 验证 Agent |
| `QualityPipeline.review_status` | `valid` / `pending_review` / `invalid` | 质量流水线 |

---

## 6. 性能基线

| 环节 | 耗时 | 说明 |
|---|---:|---|
| 单题验证 | ~4ms | 字符二元组查重 + 规则校验 |
| 10 题批量质量报告 | ~4.8s | 主要开销为 IRT 2PL 模拟校准 |
| 10 题单题均摊 | ~0.48s | 批量校准共享一次拟合 |
| 组卷 | ~6ms | 纯内存约束选题 |
| 指标接口 | 15~40ms | SQLite 聚合 + 题库统计 |

结论：单题处理耗时可控；批量越大，校准均摊越低。

---

## 7. 常见问题

| 现象 | 处理 |
|---|---|
| 端口被占用 | 换 `--port 8010`，或结束占用进程 |
| LLM 出题报配置缺失 | 本地准备 `config/config.yaml` / `.env`；验证、校准、组卷不需要 |
| 测试读到了日常运行数据 | 自测脚本已设置 `A2E_RUNTIME_DB` 隔离库；单元测试使用 `data/runtime/test_week2.sqlite3` |
| 全量 pytest 收集到队友分支用例 | 用 `venv/Scripts/python.exe -m pytest tests`，不要直接 `pytest` 仓库根目录（会把 `AI-Sample2Exam-feature-*` 快照一起收集，模块同名冲突） |
| `/api/metrics/dashboard` 的盲评/导出为 0 | 这些模块暂无数据时保持 `pending`，不填模拟值 |

---

## 8. 已知限制与待对齐

1. **胡金燕 A/B 卷样例 + 试卷结构一致性校验标准尚未拿到**：本轮未在 `AI-Sample2Exam-feature-hjy-data` 找到对应文件。当前结构一致性以 `ExamPaper` Schema 回读 + 官方蓝图配额核对作为占位，待收到后补充 A/B 卷对照。
2. **陈星洁联调问题清单已拿到**：`AI-Sample2Exam-feature-cxj-week4/cxj-frontend/docs/week4_integration_issue_list.md`，API-01~04、FIELD-01~05、PERF-01~04 已同步到 `docs/handoff/outgoing/week4/week4_integration_issue_list.md`。
3. 综合应用题尚未接入完整质量流水线（API-04 / FE-06）。
4. PDF 导出仍是预留，Demo 使用 DOCX / JSON。
5. `BaseResponse` 暂无业务错误码（API-03），前端依赖 `success/msg` 与 `X-Request-ID`。

---

## 9. 回归命令

```bash
# 全量单元测试（只跑本项目 tests/）
venv/Scripts/python.exe -m pytest tests -q

# Demo v1 全链路自测
venv/Scripts/python.exe scripts/run_demo_v1_e2e.py

# 300 / 184 题库验证报告
venv/Scripts/python.exe scripts/validate_question_bank.py \
  --bank data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl \
  --output reports/week4_bank_validation_report.md
```
