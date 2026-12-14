from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path
from statistics import mean

from core.week2_models import QuestionBankMetricsData


ROOT_DIR = Path(__file__).resolve().parents[1]
METRICS_DIR = ROOT_DIR / "data" / "frozen" / "408" / "question_bank_v3"
QUESTION_CSV = METRICS_DIR / "408_question_bank_v3.csv"
METRICS_CSV = METRICS_DIR / "408_generation_metrics_v3.csv"
SUMMARY_JSON = METRICS_DIR / "408_generation_metrics_v3_summary.json"
VALIDATION_REPORT = ROOT_DIR / "reports" / "week4_bank_validation_report.md"


class GeneratedQuestionMetrics:
    def __init__(self) -> None:
        with QUESTION_CSV.open(encoding="utf-8-sig", newline="") as handle:
            self.rows = list(csv.DictReader(handle))
        self.summary_data = (
            json.loads(SUMMARY_JSON.read_text(encoding="utf-8"))
            if SUMMARY_JSON.exists()
            else {}
        )
        self.validation_report_text = (
            VALIDATION_REPORT.read_text(encoding="utf-8")
            if VALIDATION_REPORT.exists()
            else ""
        )

    def _validation_report_counts(self) -> tuple[int, int]:
        """读取脚本生成的 300 题验证报告中的 warning / notice 计数。"""
        notice_match = re.search(
            r"\|\s*draft_tag\s*\|\s*(\d+)\s*\|",
            self.validation_report_text,
        )
        warning_match = re.search(
            r"## 警告分布.*?无警告（(\d+) 条）",
            self.validation_report_text,
            flags=re.S,
        )
        notice_count = int(notice_match.group(1)) if notice_match else 0
        warning_count = 0
        if warning_match:
            warning_count = int(warning_match.group(1))
        return warning_count, notice_count

    @staticmethod
    def _ordered(counter: Counter, keys: list[str]) -> dict[str, int]:
        return {key: counter[key] for key in keys if counter.get(key)}

    def summary(self) -> QuestionBankMetricsData:
        total = len(self.rows)
        report_warning_count, report_notice_count = self._validation_report_counts()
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
        computed_difficulty = Counter(
            row.get("difficulty_level")
            for row in self.rows
            if row.get("difficulty_level")
        )
        computed_bloom = Counter(
            row.get("bloom_level")
            for row in self.rows
            if row.get("bloom_level")
        )
        computed_answers = Counter(row.get("answer") for row in self.rows)
        computed_subjects = Counter(row.get("subject") for row in self.rows)
        computed_sources = Counter(row.get("source_type") for row in self.rows)
        computed_types = Counter(row.get("question_type") for row in self.rows)
        knowledge_point_counts = Counter(
            row.get("primary_kp_id")
            for row in self.rows
            if row.get("primary_kp_id")
        )
        structured = self.summary_data
        difficulty = structured.get("difficulty_distribution") or {
            **dict(computed_difficulty),
            "unlabeled": total - sum(computed_difficulty.values()),
        }
        bloom = structured.get("bloom_distribution") or {
            **dict(computed_bloom),
            "unlabeled": total - sum(computed_bloom.values()),
        }
        answers = structured.get("answer_distribution") or dict(computed_answers)
        subjects = structured.get("subject_distribution") or dict(computed_subjects)
        sources = (
            structured.get("source_type_distribution")
            or dict(computed_sources)
        )
        question_types = (
            structured.get("question_type_distribution")
            or dict(computed_types)
        )
        knowledge_counts = structured.get("knowledge_point_counts") or [
            {"primary_kp_id": kp_id, "count": count}
            for kp_id, count in sorted(knowledge_point_counts.items())
        ]
        return QuestionBankMetricsData(
            version=structured.get("version", "v3"),
            source_dataset=structured.get(
                "source_dataset",
                "data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl",
            ),
            total_questions=total,
            generated_questions=len(generated_rows),
            seed_questions=total - len(generated_rows),
            validation_pass_rate=structured.get(
                "validation_pass_rate",
                round(validation_passed / total, 4) if total else 0.0,
            ),
            generation_request_success_rate=(
                structured.get("generation_request_success_rate")
                or (
                    round(generated_success / len(generated_rows), 4)
                    if generated_rows
                    else 0.0
                )
            ),
            knowledge_point_coverage=structured.get(
                "knowledge_point_coverage",
                len(
                    {
                        row.get("primary_kp_id")
                        for row in self.rows
                        if row.get("primary_kp_id")
                    }
                ),
            ),
            difficulty_distribution={
                key: difficulty.get(key, 0)
                for key in ["easy", "medium", "hard", "unlabeled"]
                if difficulty.get(key, 0)
            },
            subject_distribution=dict(
                sorted(subjects.items(), key=lambda item: item[1], reverse=True)
            ),
            bloom_distribution={
                key: bloom.get(key, 0)
                for key in [
                    "remember",
                    "understand",
                    "apply",
                    "analyze",
                    "evaluate",
                    "create",
                    "unlabeled",
                ]
                if bloom.get(key, 0)
            },
            answer_distribution={
                key: answers.get(key, 0)
                for key in ["A", "B", "C", "D"]
                if answers.get(key, 0)
            },
            source_distribution=dict(
                sorted(sources.items(), key=lambda item: item[1], reverse=True)
            ),
            unclassified_counts={
                "difficulty": difficulty.get(
                    "unlabeled",
                    total - sum(computed_difficulty.values()),
                ),
                "bloom": bloom.get(
                    "unlabeled",
                    total - sum(computed_bloom.values()),
                ),
            },
            avg_analysis_length=(
                round(mean(analysis_lengths), 2) if analysis_lengths else 0.0
            ),
            min_analysis_length=min(analysis_lengths, default=0),
            max_analysis_length=max(analysis_lengths, default=0),
            source_type_distribution=dict(sources),
            question_type_distribution=dict(question_types),
            knowledge_point_counts=knowledge_counts,
            warning_count=max(
                int(structured.get("warning_count", 0)),
                report_warning_count,
            ),
            notice_count=max(
                int(structured.get("notice_count", 0)),
                report_notice_count,
            ),
            placeholder_count=int(structured.get("placeholder_count", 0)),
        )


question_metrics = GeneratedQuestionMetrics()
