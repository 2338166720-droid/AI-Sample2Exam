from __future__ import annotations

import sys
from pathlib import Path


SCRIPT_DIR = Path("cxj-frontend/scripts").resolve()
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from check_ab_consistency import evaluate_ab
from evaluate_ablation import summarize
from core.metrics import ExperimentMetrics


def _question(
    question_id: str,
    subject: str,
    difficulty: str,
    knowledge_point: str,
) -> dict:
    return {
        "question_id": question_id,
        "subject": subject,
        "question_type": "单选题",
        "difficulty": difficulty,
        "knowledge_points": [{"kp_id": knowledge_point, "kp_name": knowledge_point}],
    }


def _paper(paper_id: str, questions: list[dict], total_score: float = 10) -> dict:
    return {
        "paper": {
            "paper_id": paper_id,
            "parameters": {"total_score": total_score},
            "result_summary": {"total_score_actual": total_score},
        },
        "questions": questions,
    }


def test_ab_consistency_accepts_same_structure_without_question_reuse():
    left = _paper(
        "A",
        [
            _question("A-1", "数据结构", "easy", "KP-1"),
            _question("A-2", "操作系统", "hard", "KP-2"),
        ],
    )
    right = _paper(
        "B",
        [
            _question("B-1", "数据结构", "easy", "KP-1"),
            _question("B-2", "操作系统", "hard", "KP-2"),
        ],
    )
    report = evaluate_ab(left, right)
    assert report["passed"] is True
    assert all(item["passed"] for item in report["checks"])


def test_ab_consistency_detects_distribution_and_answer_mismatch():
    left = _paper(
        "A",
        [
            _question("A-1", "数据结构", "easy", "KP-1"),
            _question("A-2", "数据结构", "easy", "KP-2"),
        ],
    )
    right = _paper(
        "B",
        [
            _question("B-1", "操作系统", "hard", "KP-3"),
            _question("B-2", "操作系统", "hard", "KP-4"),
        ],
        total_score=20,
    )
    report = evaluate_ab(left, right)
    failures = {
        item["check"]
        for item in report["checks"]
        if not item["passed"]
    }
    assert report["passed"] is False
    assert "total_score_equal" in failures
    assert "subject_distribution" in failures
    assert "difficulty_distribution" in failures
    assert "knowledge_coverage_similarity" in failures


def test_ablation_summary_groups_and_rates():
    rows = [
        {
            "group": "no_blueprint",
            "generation_success": True,
            "validation_passed": True,
            "answer_unique": True,
            "knowledge_point_hit": False,
            "distractor_traceable": True,
            "teacher_acceptance": 4,
            "latency_ms": 1000,
        },
        {
            "group": "no_blueprint",
            "generation_success": False,
            "validation_passed": False,
            "answer_unique": True,
            "knowledge_point_hit": False,
            "distractor_traceable": False,
            "teacher_acceptance": 2,
            "latency_ms": 2000,
        },
        {
            "group": "no_validation",
            "generation_success": True,
            "validation_passed": None,
            "answer_unique": True,
            "knowledge_point_hit": True,
            "distractor_traceable": True,
            "teacher_acceptance": 3,
            "latency_ms": 1200,
        },
    ]
    summary = {row["group"]: row for row in summarize(rows)}
    assert summary["no_blueprint"]["sample_count"] == 2
    assert summary["no_blueprint"]["generation_success"] == 0.5
    assert summary["no_blueprint"]["knowledge_point_hit"] == 0.0
    assert summary["no_blueprint"]["teacher_acceptance"] == 3.0
    assert summary["no_validation"]["validation_passed"] is None
    assert summary["no_kg"]["sample_count"] == 0


def test_experiment_metrics_standard_categories():
    metrics = ExperimentMetrics.calculate_batch_metrics(
        [
            {
                "question_id": "Q1",
                "review_status": "valid",
                "combined_confidence": 0.9,
                "difficulty": "easy",
                "primary_kp_id": "KP-001",
                "discrimination": 1.5,
                "fail_categories": {},
            },
            {
                "question_id": "Q2",
                "is_valid": False,
                "confidence_score": 0.4,
                "difficulty": "hard",
                "primary_kp_id": "KP-002",
                "discrimination": 0.5,
                "fail_categories": {"answer_error": 1},
                "fail_reasons": ["答案与解析冲突"],
            },
        ]
    )
    assert metrics["overall"] == {
        "total": 2,
        "passed": 1,
        "pass_rate": 0.5,
        "avg_confidence": 0.65,
    }
    assert metrics["failure_distribution"]["answer_error"]["count"] == 1
    assert metrics["failure_distribution"]["schema_error"]["count"] == 0
    assert metrics["knowledge_coverage"]["covered"] == 2
    assert metrics["failure_samples"][0]["question_id"] == "Q2"
