from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


FAILURE_CATEGORIES = (
    "schema_error",
    "answer_error",
    "knowledge_mismatch",
    "semantic_duplicate",
    "option_conflict",
    "code_run_error",
)


class ExperimentMetrics:
    """统一批量实验指标统计口径。"""

    @staticmethod
    def _ratio(count: int, total: int) -> float:
        return round(count / total, 4) if total else 0.0

    @classmethod
    def calculate_batch_metrics(
        cls,
        results: Iterable[dict[str, Any]],
    ) -> dict[str, Any]:
        rows = list(results)
        total = len(rows)
        passed = sum(
            bool(
                row.get("is_valid")
                if row.get("is_valid") is not None
                else row.get("review_status") == "valid"
            )
            for row in rows
        )
        confidences = [
            float(
                row.get("combined_confidence", row.get("confidence_score", 0.0))
                or 0.0
            )
            for row in rows
        ]
        failure_counts = Counter()
        failure_samples = []
        for row in rows:
            categories = row.get("fail_categories") or {}
            for category, count in categories.items():
                if category in FAILURE_CATEGORIES:
                    failure_counts[category] += int(count)
            if categories:
                failure_samples.append(
                    {
                        "question_id": row.get("question_id"),
                        "fail_category": next(iter(categories)),
                        "reasons": row.get("fail_reasons") or [],
                    }
                )

        kp_ids = {
            row.get("primary_kp_id")
            or row.get("knowledge_point_id")
            or row.get("knowledge_point")
            for row in rows
            if row.get("primary_kp_id")
            or row.get("knowledge_point_id")
            or row.get("knowledge_point")
        }
        difficulty = Counter(
            row.get("difficulty_level") or row.get("difficulty") or "unlabeled"
            for row in rows
        )
        discrimination = Counter(
            row.get("discrimination_level")
            or cls._discrimination_level(row.get("discrimination"))
            for row in rows
        )
        total_failures = sum(failure_counts.values())
        return {
            "overall": {
                "total": total,
                "passed": passed,
                "pass_rate": cls._ratio(passed, total),
                "avg_confidence": (
                    round(sum(confidences) / total, 4) if total else 0.0
                ),
            },
            "failure_distribution": {
                category: {
                    "count": failure_counts.get(category, 0),
                    "ratio": cls._ratio(failure_counts.get(category, 0), total_failures),
                }
                for category in FAILURE_CATEGORIES
            },
            "knowledge_coverage": {
                "covered": len(kp_ids),
                "total": 110,
                "coverage_rate": cls._ratio(len(kp_ids), 110),
            },
            "difficulty_distribution": {
                key: difficulty.get(key, 0)
                for key in ("easy", "medium", "hard", "unlabeled")
            },
            "discrimination_distribution": {
                key: discrimination.get(key, 0)
                for key in ("low", "medium", "high")
            },
            "failure_samples": failure_samples,
        }

    @staticmethod
    def _discrimination_level(value: Any) -> str:
        if value is None:
            return "unknown"
        number = float(value)
        if number < 0.8:
            return "low"
        if number < 1.4:
            return "medium"
        return "high"

    @classmethod
    def group_by_dimension(
        cls,
        results: Iterable[dict[str, Any]],
        dimension: str,
    ) -> dict[str, dict[str, Any]]:
        groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in results:
            groups[str(row.get(dimension, "unknown"))].append(row)
        return {
            key: cls.calculate_batch_metrics(rows)
            for key, rows in sorted(groups.items())
        }

    @staticmethod
    def to_json(metrics: dict[str, Any], output: str | Path) -> None:
        Path(output).write_text(
            json.dumps(metrics, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def generate_markdown_report(metrics: dict[str, Any]) -> str:
        overall = metrics["overall"]
        lines = [
            "# 实验指标报告",
            "",
            "| 指标 | 数值 |",
            "|---|---:|",
            f"| 总题数 | {overall['total']} |",
            f"| 通过数 | {overall['passed']} |",
            f"| 通过率 | {overall['pass_rate']:.2%} |",
            f"| 平均置信度 | {overall['avg_confidence']} |",
            "",
            "## 失败原因分布",
            "",
            "| 分类 | 数量 | 比例 |",
            "|---|---:|---:|",
        ]
        for key, value in metrics["failure_distribution"].items():
            lines.append(
                f"| {key} | {value['count']} | {value['ratio']:.2%} |"
            )
        return "\n".join(lines) + "\n"
