# -*- coding: utf-8 -*-
"""第四周步骤 6：Demo v1 全链路联调自测。

本地用 FastAPI TestClient 跑通：
    题目输入 -> 自动验证 -> IRT 校准 -> 审核标记 -> 组卷 -> 指标统计

产出：
    reports/demo_v1_e2e_self_check.md
    data/runtime/week4/demo_v1_e2e.json

用法：
    venv/Scripts/python.exe scripts/run_demo_v1_e2e.py
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT_DIR = Path(__file__).resolve().parents[1]
for path in (ROOT_DIR, ROOT_DIR / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

# 隔离运行库，避免污染日常 runtime 数据
E2E_DB = ROOT_DIR / "data" / "runtime" / "week4" / "demo_v1_e2e.sqlite3"
E2E_DB.parent.mkdir(parents=True, exist_ok=True)
E2E_DB.unlink(missing_ok=True)
os.environ["A2E_RUNTIME_DB"] = str(E2E_DB)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from core.schemas import ExamPaper, MCQuestion  # noqa: E402
from validate_question_bank import load_jsonl, record_to_mc_question  # noqa: E402

BANK_PATH = (
    ROOT_DIR / "data" / "frozen" / "408" / "question_bank_v3" / "408_question_bank_v3.jsonl"
)
REPORT_PATH = ROOT_DIR / "reports" / "demo_v1_e2e_self_check.md"
ARTIFACT_PATH = ROOT_DIR / "data" / "runtime" / "week4" / "demo_v1_e2e.json"
SAMPLE_SIZE = 10
SEED = 42


def load_sample_questions() -> List[MCQuestion]:
    """从 v3.3 可用题库中取 10 道分布尽量分散的题（排除占位题）。"""
    rows = [row for row in load_jsonl(str(BANK_PATH)) if not row.get("is_placeholder")]
    if len(rows) < SAMPLE_SIZE:
        raise SystemExit(f"可用题库不足 {SAMPLE_SIZE} 道")
    step = len(rows) / SAMPLE_SIZE
    picked = [rows[min(int(index * step), len(rows) - 1)] for index in range(SAMPLE_SIZE)]
    return [record_to_mc_question(row) for row in picked]


class Recorder:
    """记录每次接口调用的状态码与耗时。"""

    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.rows: List[Tuple[str, str, int, bool, float, str]] = []

    def get(self, path: str, **kwargs) -> Any:
        return self._call("GET", path, **kwargs)

    def post(self, path: str, **kwargs) -> Any:
        return self._call("POST", path, **kwargs)

    def _call(self, method: str, path: str, **kwargs) -> Any:
        start = time.perf_counter()
        response = self.client.request(method, path, **kwargs)
        elapsed = time.perf_counter() - start
        if "application/json" in response.headers.get("content-type", ""):
            try:
                body = response.json()
            except ValueError:
                body = {"_text": response.text}
        else:
            body = {"_text": response.text}
        self.rows.append(
            (
                method,
                path,
                response.status_code,
                bool(body.get("success", response.status_code == 200)),
                round(elapsed, 4),
                str(body.get("msg", ""))[:80],
            )
        )
        return body


def build_blueprint_payload(pool: List[MCQuestion]) -> Dict[str, Any]:
    """按待组卷题目池生成可行蓝图：题量=池大小，难度=池分布，范围=池知识点。"""
    difficulties = Counter(question.difficulty.value for question in pool)
    total = len(pool)
    return {
        "exam_title": "Demo v1 全链路自测卷",
        "total_score": total * 2,
        "total_question_count": total,
        "question_type_ratio": {"single_choice": 1.0},
        "knowledge_scope": sorted({question.knowledge_point for question in pool}),
        "difficulty_distribution": {
            key: value / total for key, value in difficulties.items()
        },
        "time_limit": 30,
    }


def main() -> None:
    client = TestClient(app)
    rec = Recorder(client)
    questions = load_sample_questions()
    question_payloads = [question.model_dump(mode="json") for question in questions]

    # 1. 基础读接口
    health = rec.get("/health")
    questions_page = rec.get("/api/questions", params={"page": 1, "page_size": 5})
    facets = rec.get("/api/questions/facets")
    blueprints = rec.get("/api/blueprints", params={"scope": "subject_overall"})
    openapi = client.get("/openapi.json").json()
    openapi_paths = sorted(openapi.get("paths", {}))

    # 2. 单题验证 + 批量质量报告（题目输入 → 验证 → 校准 → 审核标记）
    single_validate = rec.post(
        "/api/question/validate", json={"question": question_payloads[0]}
    )
    batch_start = time.perf_counter()
    batch = rec.post(
        "/api/quality/report/batch",
        json={"questions": question_payloads, "use_cache": False},
    )
    batch_elapsed = round(time.perf_counter() - batch_start, 4)
    results = batch.get("data") or []

    valid_pool: List[MCQuestion] = []
    by_id = {question.question_id: question for question in questions}
    for result in results:
        if result.get("review_status") in {"valid", "pending_review"}:
            question = by_id.get(result.get("question_id"))
            if question is not None:
                valid_pool.append(question)

    # 3. 人工审核标记（模拟教师对前 3 道题做决定）
    review_targets = valid_pool[:3]
    review_records = []
    for index, question in enumerate(review_targets):
        decision = "reject" if index == 2 else "approve"
        body = rec.post(
            f"/api/questions/{question.question_id}/review",
            json={
                "decision": decision,
                "reason_code": "E2E_CHECK" if decision == "reject" else None,
                "comment": "Demo v1 全链路自测",
                "reviewer": "e2e",
            },
        )
        if body.get("success"):
            review_records.append(body["data"])
    pending = rec.get("/api/reviews/pending")
    history = rec.get(
        f"/api/questions/{review_targets[0].question_id}/review-history"
    ) if review_targets else {}

    # 4. 组卷（严格 ExamPaper）
    blueprint = build_blueprint_payload(valid_pool)
    compose = rec.post(
        "/api/paper/compose",
        json={
            "question_pool": [q.model_dump(mode="json") for q in valid_pool],
            "blueprint": blueprint,
            "seed": SEED,
            "paper_id": "PAPER-DEMO-V1-E2E",
        },
    )
    paper_payload = compose.get("data") or {}
    paper = ExamPaper(**paper_payload) if paper_payload else None

    # 5. 指标统计
    dashboard = rec.get("/api/metrics/dashboard")
    experiment = rec.get("/api/metrics/experiment")
    summary = rec.get("/api/metrics/questions/summary")
    stage4 = rec.get("/api/metrics/stage4.csv")

    # 6. 统计与断言
    status_counts = Counter(result.get("review_status") for result in results)
    fail_categories: Counter = Counter()
    methods: Counter = Counter()
    discrimination: List[float] = []
    confidences: List[float] = []
    for result in results:
        validation = result.get("validation_report") or {}
        fail_categories.update(validation.get("fail_categories") or {})
        confidences.append(float(result.get("combined_confidence") or 0.0))
        params = result.get("difficulty_params") or {}
        if params:
            methods[params.get("calibrate_method")] += 1
            if params.get("discrimination") is not None:
                discrimination.append(float(params["discrimination"]))

    dashboard_data = dashboard.get("data") or {}
    assertions = {
        "health.success": health.get("success") is True,
        "questions.total=184": (questions_page.get("data") or {}).get("total") == 184,
        "facets.success": facets.get("success") is True,
        "blueprints.count=4": len(blueprints.get("data") or []) == 4,
        "single_validate.success": single_validate.get("success") is True,
        "batch.count=10": len(results) == SAMPLE_SIZE,
        "batch.status_marked": all(result.get("review_status") for result in results),
        "review.saved=3": len(review_records) == 3,
        "review.pending.visible": pending.get("success") is True,
        "review.history.visible": history.get("success") is True,
        "compose.success": compose.get("success") is True,
        "compose.schema": paper is not None,
        "compose.questions=valid_pool": paper is not None
        and paper.total_questions == len(valid_pool),
        "dashboard.run_total=10": dashboard_data.get("quality_report_total")
        == SAMPLE_SIZE,
        "dashboard.paper_total>=1": dashboard_data.get("composed_paper_total", 0) >= 1,
        "dashboard.latest_paper": (dashboard_data.get("latest_paper") or {}).get(
            "paper_id"
        )
        == "PAPER-DEMO-V1-E2E",
        "experiment.success": experiment.get("success") is True,
        "summary.success": summary.get("success") is True,
        "stage4.csv": "indicator_id,indicator,value,target,status,source"
        in stage4.get("_text", ""),
        "openapi.compose": "/api/paper/compose" in openapi_paths,
        "openapi.quality.batch": "/api/quality/report/batch" in openapi_paths,
    }
    failures = [name for name, ok in assertions.items() if not ok]

    artifact = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "database": str(E2E_DB),
        "sample_size": SAMPLE_SIZE,
        "status_counts": dict(status_counts),
        "fail_categories": dict(fail_categories),
        "calibration_methods": dict(methods),
        "mean_combined_confidence": round(statistics.mean(confidences), 4)
        if confidences
        else None,
        "discrimination_range": [min(discrimination), max(discrimination)]
        if discrimination
        else None,
        "batch_elapsed_seconds": batch_elapsed,
        "per_question_seconds": round(batch_elapsed / max(len(results), 1), 4),
        "paper": paper_payload,
        "dashboard": dashboard_data,
        "assertions": assertions,
        "failures": failures,
        "calls": [
            {
                "method": method,
                "path": path,
                "status_code": status_code,
                "success": success,
                "elapsed_seconds": elapsed,
                "msg": msg,
            }
            for method, path, status_code, success, elapsed, msg in rec.rows
        ],
    }
    ARTIFACT_PATH.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT_PATH.write_text(
        json.dumps(artifact, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n"
    )

    render_report(artifact, assertions, failures)
    if failures:
        raise SystemExit(f"全链路自测失败：{failures}")
    print(
        f"e2e ok calls={len(rec.rows)} batch={len(results)} "
        f"valid={status_counts.get('valid', 0)} paper={paper.total_questions if paper else 0} "
        f"per_question={artifact['per_question_seconds']}s report={REPORT_PATH}"
    )


def render_report(
    artifact: Dict[str, Any], assertions: Dict[str, bool], failures: List[str]
) -> None:
    dashboard = artifact.get("dashboard") or {}
    paper = artifact.get("paper") or {}
    discrimination = artifact.get("discrimination_range")
    lines = [
        "# Demo v1 全链路联调自测报告",
        "",
        f"- 生成时间：{artifact['generated_at']}",
        f"- 运行方式：FastAPI TestClient（进程内，不另起端口）",
        f"- 隔离运行库：`{artifact['database']}`",
        f"- 输入：v3.3 题库可用题（排除 116 道占位题）取 {artifact['sample_size']} 道",
        "",
        "> 说明：本报告由 `scripts/run_demo_v1_e2e.py` 自动生成，所有数字来自本次实际调用，不手工修改。",
        "",
        "## 1. 接口调用记录",
        "",
        "| 方法 | 路径 | HTTP | success | 耗时(s) | 备注 |",
        "| --- | --- | ---: | --- | ---: | --- |",
    ]
    for call in artifact["calls"]:
        lines.append(
            f"| {call['method']} | `{call['path']}` | {call['status_code']} | "
            f"{call['success']} | {call['elapsed_seconds']:.4f} | {call['msg']} |"
        )
    lines += [
        "",
        "## 2. 质量流水线（10 题）",
        "",
        "| 指标 | 结果 |",
        "| --- | --- |",
        f"| 输入题量 | {artifact['sample_size']} |",
        f"| 审核状态分布 | {artifact['status_counts']} |",
        f"| 平均综合置信度 | {artifact['mean_combined_confidence']} |",
        f"| 失败分类 | {artifact['fail_categories'] or '无'} |",
        f"| IRT 校准方法 | {artifact['calibration_methods']} |",
        f"| 区分度 a 范围 | {discrimination[0]:.4f} ~ {discrimination[1]:.4f} |"
        if discrimination
        else "| 区分度 a 范围 | 无 |",
        "",
        f"- 批量接口总耗时：**{artifact['batch_elapsed_seconds']:.4f}s**，"
        f"单题均摊 **{artifact['per_question_seconds']:.4f}s**（验证 + 校准 + 审核标记）。",
        "",
        "## 3. 组卷结果",
        "",
        "| 维度 | 结果 |",
        "| --- | --- |",
        f"| paper_id | `{paper.get('paper_id')}` |",
        f"| 标题 | {paper.get('paper_title')} |",
        f"| 题量 | {paper.get('total_questions')} |",
        f"| 总分 | {paper.get('total_score')} |",
        f"| 平均难度 | {paper.get('average_difficulty')} |",
        f"| 知识点覆盖率 | {paper.get('coverage_rate')} |",
        "",
        "## 4. 指标面板快照",
        "",
        "| 字段 | 值 |",
        "| --- | --- |",
        f"| question_total | {dashboard.get('question_total')} |",
        f"| placeholder_count | {dashboard.get('placeholder_count')} |",
        f"| validation_run_total | {dashboard.get('validation_run_total')} |",
        f"| quality_report_total | {dashboard.get('quality_report_total')} |",
        f"| quality_status_distribution | {dashboard.get('quality_status_distribution')} |",
        f"| mean_combined_confidence | {dashboard.get('mean_combined_confidence')} |",
        f"| fail_category_distribution | {dashboard.get('fail_category_distribution')} |",
        f"| reviewed_total | {dashboard.get('reviewed_total')} |",
        f"| approval_rate | {dashboard.get('approval_rate')} |",
        f"| composed_paper_total | {dashboard.get('composed_paper_total')} |",
        f"| latest_paper | {(dashboard.get('latest_paper') or {}).get('paper_id')} |",
        "",
        "## 5. 验收断言",
        "",
        "| 断言 | 结果 |",
        "| --- | --- |",
    ]
    for name, ok in assertions.items():
        lines.append(f"| {name} | {'通过' if ok else '失败'} |")
    lines += [
        "",
        f"- 失败项：{failures or '无'}。",
        "",
        "## 6. 对接材料状态",
        "",
        "- 陈星洁《第四周前后端联调问题清单》：已找到 `AI-Sample2Exam-feature-cxj-week4/cxj-frontend/docs/week4_integration_issue_list.md`，API-01~04、FIELD-01~05、PERF-01~04 已同步到 `docs/handoff/outgoing/week4/week4_integration_issue_list.md`。",
        "- 胡金燕 A/B 卷样例与试卷结构一致性校验标准：本轮未在 `AI-Sample2Exam-feature-hjy-data` 找到对应文件；结构一致性暂以本报告第 3 节 `ExamPaper` 字段核对 + 官方蓝图配额核对作为占位，待 HJY 提供后补充 A/B 卷对照项。",
        "",
        "## 7. 复现",
        "",
        "```bash",
        "venv/Scripts/python.exe scripts/run_demo_v1_e2e.py",
        "```",
        "",
    ]
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()


