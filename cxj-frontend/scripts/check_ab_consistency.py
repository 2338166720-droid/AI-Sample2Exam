from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


def load_export(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def normalized(counter: Counter[str]) -> dict[str, float]:
    total = sum(counter.values())
    if not total:
        return {}
    return {key: value / total for key, value in counter.items()}


def max_abs_deviation(left: Counter[str], right: Counter[str]) -> float:
    left_ratios = normalized(left)
    right_ratios = normalized(right)
    keys = set(left_ratios) | set(right_ratios)
    return max(
        (abs(left_ratios.get(key, 0.0) - right_ratios.get(key, 0.0)) for key in keys),
        default=0.0,
    )


def jaccard(left: set[str], right: set[str]) -> float:
    union = left | right
    return len(left & right) / len(union) if union else 1.0


def evaluate_ab(
    left: dict[str, Any],
    right: dict[str, Any],
    *,
    distribution_tolerance: float = 0.05,
    knowledge_tolerance: float = 0.20,
    overlap_tolerance: float = 0.50,
) -> dict[str, Any]:
    left_questions = left.get("questions") or []
    right_questions = right.get("questions") or []
    left_summary = (left.get("paper") or {}).get("result_summary") or {}
    right_summary = (right.get("paper") or {}).get("result_summary") or {}
    left_parameters = (left.get("paper") or {}).get("parameters") or {}
    right_parameters = (right.get("paper") or {}).get("parameters") or {}

    left_subjects = Counter(item.get("subject") or "unknown" for item in left_questions)
    right_subjects = Counter(item.get("subject") or "unknown" for item in right_questions)
    left_types = Counter(item.get("question_type") or "unknown" for item in left_questions)
    right_types = Counter(item.get("question_type") or "unknown" for item in right_questions)
    left_difficulties = Counter(
        item.get("difficulty") or "uncalibrated" for item in left_questions
    )
    right_difficulties = Counter(
        item.get("difficulty") or "uncalibrated" for item in right_questions
    )

    def knowledge_ids(questions: list[dict[str, Any]]) -> set[str]:
        return {
            item.get("kp_id")
            for question in questions
            for item in question.get("knowledge_points") or []
            if item.get("kp_id")
        }

    left_ids = {item.get("question_id") for item in left_questions}
    right_ids = {item.get("question_id") for item in right_questions}
    overlap = len(left_ids & right_ids) / max(len(left_ids | right_ids), 1)
    subject_deviation = max_abs_deviation(left_subjects, right_subjects)
    type_deviation = max_abs_deviation(left_types, right_types)
    difficulty_deviation = max_abs_deviation(
        left_difficulties,
        right_difficulties,
    )
    knowledge_similarity = jaccard(
        knowledge_ids(left_questions),
        knowledge_ids(right_questions),
    )
    left_score = left_summary.get("total_score_actual", left_parameters.get("total_score"))
    right_score = right_summary.get(
        "total_score_actual",
        right_parameters.get("total_score"),
    )

    checks = [
        {
            "check": "question_count_equal",
            "passed": len(left_questions) == len(right_questions),
            "value": [len(left_questions), len(right_questions)],
        },
        {
            "check": "total_score_equal",
            "passed": left_score == right_score,
            "value": [left_score, right_score],
        },
        {
            "check": "subject_distribution",
            "passed": subject_deviation <= distribution_tolerance,
            "value": round(subject_deviation, 4),
            "tolerance": distribution_tolerance,
        },
        {
            "check": "type_distribution",
            "passed": type_deviation <= distribution_tolerance,
            "value": round(type_deviation, 4),
            "tolerance": distribution_tolerance,
        },
        {
            "check": "difficulty_distribution",
            "passed": difficulty_deviation <= distribution_tolerance,
            "value": round(difficulty_deviation, 4),
            "tolerance": distribution_tolerance,
        },
        {
            "check": "knowledge_coverage_similarity",
            "passed": knowledge_similarity >= 1 - knowledge_tolerance,
            "value": round(knowledge_similarity, 4),
            "tolerance": knowledge_tolerance,
        },
        {
            "check": "question_overlap",
            "passed": overlap <= overlap_tolerance,
            "value": round(overlap, 4),
            "tolerance": overlap_tolerance,
        },
    ]
    return {
        "passed": all(item["passed"] for item in checks),
        "checks": checks,
        "left": {
            "paper_id": (left.get("paper") or {}).get("paper_id"),
            "question_count": len(left_questions),
            "subject_distribution": dict(left_subjects),
            "type_distribution": dict(left_types),
            "difficulty_distribution": dict(left_difficulties),
            "knowledge_ids": sorted(knowledge_ids(left_questions)),
        },
        "right": {
            "paper_id": (right.get("paper") or {}).get("paper_id"),
            "question_count": len(right_questions),
            "subject_distribution": dict(right_subjects),
            "type_distribution": dict(right_types),
            "difficulty_distribution": dict(right_difficulties),
            "knowledge_ids": sorted(knowledge_ids(right_questions)),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="比对 A/B 两套导出试卷的结构一致性")
    parser.add_argument("paper_a")
    parser.add_argument("paper_b")
    parser.add_argument("--distribution-tolerance", type=float, default=0.05)
    parser.add_argument("--knowledge-tolerance", type=float, default=0.20)
    parser.add_argument("--overlap-tolerance", type=float, default=0.50)
    args = parser.parse_args()
    report = evaluate_ab(
        load_export(args.paper_a),
        load_export(args.paper_b),
        distribution_tolerance=args.distribution_tolerance,
        knowledge_tolerance=args.knowledge_tolerance,
        overlap_tolerance=args.overlap_tolerance,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

