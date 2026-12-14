from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[2]
BASELINE_FILE = (
    ROOT_DIR
    / "data"
    / "frozen"
    / "408"
    / "v3.3_unified_baseline_release"
    / "408_question_bank_v3.jsonl"
)
OUTPUT_DIR = ROOT_DIR / "docs" / "integration" / "hjy-week4" / "mvp"

SUBJECT_QUOTA = 15
DIFFICULTY_QUOTA = {
    "easy": 4,
    "medium": 8,
    "hard": 3,
}
DIFFICULTY_ORDER = {"easy": 0, "medium": 1, "hard": 2}
BLOOM_ORDER = {
    "remember": 0,
    "understand": 1,
    "apply": 2,
    "analyze": 3,
    "evaluate": 4,
    "create": 5,
}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def normalize_record(record: dict[str, Any]) -> dict[str, Any]:
    question_id = record.get("question_id") or record.get("id") or ""
    stem_text = record.get("stem_text") or record.get("stem") or ""
    explanation_text = (
        record.get("explanation_text") or record.get("analysis") or ""
    )
    knowledge_points = record.get("knowledge_points") or []
    if not knowledge_points and record.get("primary_kp_id"):
        knowledge_points = [
            {
                "kp_id": record["primary_kp_id"],
                "kp_name": record.get("primary_kp_name") or "",
            }
        ]

    return {
        "id": question_id,
        "question_id": question_id,
        "subject": record.get("subject") or "",
        "question_type": record.get("question_type") or "single_choice",
        "year": int(record.get("year") or 0),
        "question_number": int(record.get("question_number") or 0),
        "stem_text": stem_text,
        "stem": stem_text,
        "options": record.get("options") or [],
        "answer": record.get("answer") or "",
        "explanation_text": explanation_text,
        "analysis": explanation_text,
        "images": record.get("images") or [],
        "tags": record.get("tags") or [],
        "knowledge_points": knowledge_points,
        "knowledge_point_ids": record.get("knowledge_point_ids")
        or [item.get("kp_id") for item in knowledge_points if item.get("kp_id")],
        "primary_kp_id": record.get("primary_kp_id") or "",
        "primary_kp_name": record.get("primary_kp_name") or "",
        "difficulty": record.get("difficulty"),
        "difficulty_level": record.get("difficulty_level") or "",
        "bloom_level": record.get("bloom_level") or "",
        "misconception_tag_id": record.get("misconception_tag_id"),
        "misconception_tag": record.get("misconception_tag"),
        "source_type": record.get("source_type") or "",
        "generation_status": record.get("generation_status") or "",
        "validation_status": record.get("validation_status") or "",
        "is_placeholder": bool(record.get("is_placeholder")),
        "answer_available": bool(record.get("answer_available", True)),
        "shared_context_id": record.get("shared_context_id") or "",
    }


def is_complete(record: dict[str, Any]) -> bool:
    return all(
        [
            record.get("question_id"),
            record.get("subject"),
            record.get("question_type"),
            record.get("stem_text"),
            len(record.get("options") or []) == 4,
            record.get("answer"),
            record.get("explanation_text"),
            record.get("primary_kp_id"),
            record.get("primary_kp_name"),
            record.get("difficulty_level") in DIFFICULTY_QUOTA,
            record.get("bloom_level") in BLOOM_ORDER,
            record.get("validation_status") == "passed",
        ]
    )


def round_robin_by_bloom(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row["bloom_level"]].append(row)
    for level in grouped:
        grouped[level].sort(key=lambda item: item["question_id"])
    levels = sorted(grouped, key=lambda level: BLOOM_ORDER.get(level, 99))
    ordered: list[dict[str, Any]] = []
    while any(grouped[level] for level in levels):
        for level in levels:
            if grouped[level]:
                ordered.append(grouped[level].pop(0))
    return ordered


def select_for_subject(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    used_ids: set[str] = set()
    for difficulty, quota in DIFFICULTY_QUOTA.items():
        candidates = [
            row
            for row in rows
            if row["difficulty_level"] == difficulty
            and row["question_id"] not in used_ids
        ]
        candidates = round_robin_by_bloom(candidates)
        kp_seen: set[str] = set()
        first_pass: list[dict[str, Any]] = []
        second_pass: list[dict[str, Any]] = []
        for row in candidates:
            if row["primary_kp_id"] not in kp_seen:
                first_pass.append(row)
                kp_seen.add(row["primary_kp_id"])
            else:
                second_pass.append(row)
        chosen = (first_pass + second_pass)[:quota]
        selected.extend(chosen)
        used_ids.update(row["question_id"] for row in chosen)

    if len(selected) < SUBJECT_QUOTA:
        remaining = [
            row
            for row in rows
            if row["question_id"] not in used_ids
        ]
        remaining = round_robin_by_bloom(remaining)
        selected.extend(remaining[: SUBJECT_QUOTA - len(selected)])
    return selected[:SUBJECT_QUOTA]


def summarize(records: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "total": len(records),
        "subject": dict(sorted(Counter(r["subject"] for r in records).items())),
        "difficulty_level": dict(
            sorted(
                Counter(
                    r["difficulty_level"] for r in records
                ).items(),
                key=lambda item: DIFFICULTY_ORDER.get(item[0], 99),
            )
        ),
        "bloom_level": dict(
            sorted(
                Counter(r["bloom_level"] for r in records).items(),
                key=lambda item: BLOOM_ORDER.get(item[0], 99),
            )
        ),
        "source_type": dict(
            sorted(Counter(r["source_type"] for r in records).items())
        ),
        "placeholder_count": sum(1 for r in records if r["is_placeholder"]),
        "unique_question_ids": len({r["question_id"] for r in records}),
    }


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_json(path: Path, value: Any) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, default=BASELINE_FILE)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()

    baseline = read_jsonl(args.baseline)
    usable = [
        row
        for row in baseline
        if not row.get("is_placeholder", False)
        and row.get("validation_status") == "passed"
    ]
    normalized = [normalize_record(row) for row in usable]
    complete = [row for row in normalized if is_complete(row)]

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in complete:
        grouped[row["subject"]].append(row)

    selected: list[dict[str, Any]] = []
    for subject in sorted(grouped):
        selected.extend(select_for_subject(grouped[subject]))

    if not 40 <= len(selected) <= 60:
        raise ValueError(
            f"MVP subset size must be 40-60, got {len(selected)}"
        )
    if any(row["is_placeholder"] for row in selected):
        raise ValueError("Placeholder question entered MVP subset")
    if len({row["question_id"] for row in selected}) != len(selected):
        raise ValueError("Duplicate question_id in MVP subset")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(args.output_dir / "mvp_question_subset_v1.jsonl", selected)
    write_json(
        args.output_dir / "mvp_selection_summary_v1.json",
        summarize(selected),
    )
    print(json.dumps(summarize(selected), ensure_ascii=False))


if __name__ == "__main__":
    main()
