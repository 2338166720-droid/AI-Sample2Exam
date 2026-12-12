from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path("data/frozen/408/question_bank_v3")
TAGS_PATH = Path("data/frozen/408/misconception_tags/misconception_tags_v2.csv")
BANK_PATH = ROOT / "408_question_bank_v3.jsonl"
CSV_PATH = ROOT / "408_question_bank_v3.csv"
COMPATIBLE_PATH = ROOT / "408_question_bank_v3_dyh_mc_compatible.json"
SUMMARY_PATH = ROOT / "408_generation_metrics_v3_summary.json"
METRICS_CSV_PATH = ROOT / "408_generation_metrics_v3.csv"
BASELINE_VERSION = "v3.3_unified_baseline"

DIFFICULTY_ORDER = ("easy", "medium", "hard")
BLOOM_ORDER = (
    "remember",
    "understand",
    "apply",
    "analyze",
    "evaluate",
    "create",
)
ANSWER_ORDER = ("A", "B", "C", "D")
IMAGE_HINTS = (
    "上图",
    "下图",
    "如图",
    "见图",
    "图所示",
    "见上图",
    "见下图",
)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def record_text(record: dict[str, Any]) -> str:
    return (
        str(record.get("stem") or record.get("stem_text") or "")
        + str(record.get("analysis") or record.get("explanation_text") or "")
    )


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_placeholder(record: dict[str, Any]) -> bool:
    return (
        record.get("is_placeholder") is True
        or record.get("source_type") == "kg_rag_deterministic_fallback"
    )


def ordered_counts(
    values: list[str],
    order: tuple[str, ...],
) -> dict[str, int]:
    counts = Counter(values)
    return {key: counts[key] for key in order if counts[key]}


def load_draft_tag_ids() -> set[str]:
    if not TAGS_PATH.exists():
        return set()
    with TAGS_PATH.open(encoding="utf-8-sig", newline="") as handle:
        return {
            row["tag_id"]
            for row in csv.DictReader(handle)
            if row.get("status") == "draft"
        }


def build_summary(bank: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(bank)
    placeholder_count = sum(is_placeholder(record) for record in bank)
    validation_passed = sum(
        record.get("validation_status") == "passed" for record in bank
    )
    generated_count = sum(record.get("source_type") != "seed" for record in bank)
    generated_passed = sum(
        record.get("source_type") != "seed"
        and record.get("validation_status") == "passed"
        for record in bank
    )
    analysis_lengths = [
        len(str(record.get("analysis") or record.get("explanation_text") or ""))
        for record in bank
    ]
    draft_tag_ids = load_draft_tag_ids()
    warning_count = sum(
        any(hint in record_text(record) for hint in IMAGE_HINTS)
        and not record.get("images")
        for record in bank
    )
    notice_count = sum(
        record.get("misconception_tag_id") in draft_tag_ids for record in bank
    )

    return {
        "baseline_version": BASELINE_VERSION,
        "version": "v3.3",
        "panel": "题库质量指标面板",
        "source_dataset": str(BANK_PATH).replace("\\", "/"),
        "source_dataset_sha256": file_sha256(BANK_PATH),
        "total_questions": total,
        "available_questions": total - placeholder_count,
        "placeholder_count": placeholder_count,
        "validation_pass_rate": round(validation_passed / total, 4) if total else 0,
        "generation_request_success_rate": (
            round(generated_passed / generated_count, 4) if generated_count else 0
        ),
        "knowledge_point_coverage": len(
            {
                record.get("primary_kp_id")
                for record in bank
                if record.get("primary_kp_id")
            }
        ),
        "difficulty_distribution": ordered_counts(
            [str(record.get("difficulty_level") or "unlabeled") for record in bank],
            (*DIFFICULTY_ORDER, "unlabeled"),
        ),
        "subject_distribution": dict(
            sorted(
                Counter(
                    str(record.get("subject") or "unlabeled") for record in bank
                ).items()
            )
        ),
        "bloom_distribution": ordered_counts(
            [str(record.get("bloom_level") or "unlabeled") for record in bank],
            (*BLOOM_ORDER, "unlabeled"),
        ),
        "answer_distribution": ordered_counts(
            [str(record.get("answer") or "unlabeled") for record in bank],
            (*ANSWER_ORDER, "unlabeled"),
        ),
        "source_type_distribution": dict(
            sorted(
                Counter(
                    str(record.get("source_type") or "unlabeled") for record in bank
                ).items()
            )
        ),
        "question_type_distribution": dict(
            sorted(
                Counter(
                    str(record.get("question_type") or "unlabeled") for record in bank
                ).items()
            )
        ),
        "warning_count": warning_count,
        "notice_count": notice_count,
        "avg_analysis_length": round(sum(analysis_lengths) / total, 2) if total else 0,
        "min_analysis_length": min(analysis_lengths) if analysis_lengths else 0,
        "max_analysis_length": max(analysis_lengths) if analysis_lengths else 0,
        "knowledge_point_counts": [
            {"primary_kp_id": key, "count": value}
            for key, value in sorted(
                Counter(
                    record.get("primary_kp_id") or "unlabeled" for record in bank
                ).items()
            )
        ],
    }


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def write_question_csv(
    path: Path,
    records: list[dict[str, Any]],
) -> None:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    for row in rows:
        question_id = row.get("question_id") or row.get("id")
        record = next(
            (item for item in records if item.get("question_id") == question_id),
            None,
        )
        if record is None:
            continue
        if "question_type" in row:
            row["question_type"] = record.get("question_type", "")

    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_compatible_jsonl_style(
    path: Path,
    bank: list[dict[str, Any]],
) -> None:
    compatible = json.loads(path.read_text(encoding="utf-8-sig"))
    bank_by_id = {record.get("question_id"): record for record in bank}
    for record in compatible:
        source = bank_by_id.get(record.get("question_id"))
        if source is None:
            continue
        record["source_type"] = source.get("source_type", "")
        record["is_placeholder"] = is_placeholder(source)
        record["placeholder_reason"] = source.get("placeholder_reason")
        record["question_type"] = source.get("question_type", record.get("question_type"))

    path.write_text(
        json.dumps(compatible, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def write_metrics_csv(path: Path, summary: dict[str, Any]) -> None:
    rows: list[dict[str, str]] = []

    def append(dimension: str, distribution: dict[str, int]) -> None:
        for value, count in distribution.items():
            rows.append({"dimension": dimension, "value": value, "count": str(count)})

    append("按学科", summary["subject_distribution"])
    append("按Bloom层级", summary["bloom_distribution"])
    append("按难度", summary["difficulty_distribution"])
    append("按生成来源", summary["source_type_distribution"])
    append("按答案", summary["answer_distribution"])
    append("按题型", summary["question_type_distribution"])
    for item in summary["knowledge_point_counts"]:
        rows.append(
            {
                "dimension": "按知识点",
                "value": item["primary_kp_id"],
                "count": str(item["count"]),
            }
        )

    rows.extend(
        [
            {
                "dimension": "总量",
                "value": "questions",
                "count": str(summary["total_questions"]),
            },
            {
                "dimension": "总量",
                "value": "available",
                "count": str(summary["available_questions"]),
            },
            {
                "dimension": "总量",
                "value": "placeholder",
                "count": str(summary["placeholder_count"]),
            },
        ]
    )

    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["dimension", "value", "count"],
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def normalize_bank(bank: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for record in bank:
        if record.get("question_type") in {"单选题", "single_choice"}:
            record["question_type"] = "single_choice"
    return bank


def main() -> None:
    bank = normalize_bank(load_jsonl(BANK_PATH))
    write_jsonl(BANK_PATH, bank)
    write_question_csv(CSV_PATH, bank)
    write_compatible_jsonl_style(COMPATIBLE_PATH, bank)

    summary = build_summary(bank)
    SUMMARY_PATH.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    write_metrics_csv(METRICS_CSV_PATH, summary)
    print(f"baseline_version={BASELINE_VERSION}")
    print(f"total_questions={summary['total_questions']}")
    print(f"available_questions={summary['available_questions']}")
    print(f"placeholder_count={summary['placeholder_count']}")


if __name__ == "__main__":
    main()
