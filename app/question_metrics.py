from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path
from statistics import mean

from core.week2_models import QuestionBankMetricsData


ROOT_DIR = Path(__file__).resolve().parents[1]
METRICS_DIR = ROOT_DIR / "data" / "frozen" / "408" / "generated_questions"
QUESTION_CSV = METRICS_DIR / "408_question_bank_v3.csv"
METRICS_CSV = METRICS_DIR / "408_generation_metrics_v3.csv"


class GeneratedQuestionMetrics:
    def __init__(self) -> None:
        with QUESTION_CSV.open(encoding="utf-8-sig", newline="") as handle:
            self.rows = list(csv.DictReader(handle))

    @staticmethod
    def _ordered(counter: Counter, keys: list[str]) -> dict[str, int]:
        return {key: counter[key] for key in keys if counter.get(key)}

    def summary(self) -> QuestionBankMetricsData:
        total = len(self.rows)
        validation_passed = sum(
            row.get("validation_status") == "passed" for row in self.rows
        )
        generated_rows = [
            row for row in self.rows if row.get("source_type") != "seed"
        ]
        generated_success = sum(
            row.get("generation_status") == "passed" for row in generated_rows
        )
        analysis_lengths = [len(row.get("analysis") or "") for row in self.rows]
        difficulty = Counter(
            row.get("difficulty_level")
            for row in self.rows
            if row.get("difficulty_level")
        )
        bloom = Counter(
            row.get("bloom_level")
            for row in self.rows
            if row.get("bloom_level")
        )
        answers = Counter(row.get("answer") for row in self.rows)
        subjects = Counter(row.get("subject") for row in self.rows)
        sources = Counter(row.get("source_type") for row in self.rows)
        return QuestionBankMetricsData(
            version="v3",
            source_dataset=(
                "data/frozen/408/generated_questions/"
                "408_question_bank_v3.csv"
            ),
            total_questions=total,
            generated_questions=len(generated_rows),
            seed_questions=total - len(generated_rows),
            validation_pass_rate=round(validation_passed / total, 4) if total else 0.0,
            generation_request_success_rate=(
                round(generated_success / len(generated_rows), 4)
                if generated_rows
                else 0.0
            ),
            knowledge_point_coverage=len(
                {row.get("primary_kp_id") for row in self.rows if row.get("primary_kp_id")}
            ),
            difficulty_distribution=self._ordered(
                difficulty, ["easy", "medium", "hard"]
            ),
            subject_distribution=dict(
                sorted(subjects.items(), key=lambda item: item[1], reverse=True)
            ),
            bloom_distribution=self._ordered(
                bloom,
                [
                    "remember",
                    "understand",
                    "apply",
                    "analyze",
                    "evaluate",
                    "create",
                ],
            ),
            answer_distribution=self._ordered(answers, ["A", "B", "C", "D"]),
            source_distribution=dict(
                sorted(sources.items(), key=lambda item: item[1], reverse=True)
            ),
            unclassified_counts={
                "difficulty": total - sum(difficulty.values()),
                "bloom": total - sum(bloom.values()),
            },
            avg_analysis_length=(
                round(mean(analysis_lengths), 2) if analysis_lengths else 0.0
            ),
            min_analysis_length=min(analysis_lengths, default=0),
            max_analysis_length=max(analysis_lengths, default=0),
        )


question_metrics = GeneratedQuestionMetrics()
