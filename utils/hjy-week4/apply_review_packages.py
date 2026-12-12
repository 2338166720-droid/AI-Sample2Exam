import argparse
import csv
import json
from pathlib import Path


ROOT = Path("data/frozen/408")
TAG_CSV_PATH = ROOT / "misconception_tags" / "misconception_tags_v2.csv"
TAG_JSONL_PATH = ROOT / "misconception_tags" / "misconception_tags_v2.jsonl"
BANK_JSONL_PATH = ROOT / "question_bank_v3" / "408_question_bank_v3.jsonl"
BANK_CSV_PATH = ROOT / "question_bank_v3" / "408_question_bank_v3.csv"
TAG_REVIEW_PATH = ROOT / "review" / "draft_tag_review_package_v1_reviewed.csv"
SEED_REVIEW_PATH = ROOT / "review" / "seed_metadata_review_package_v1_reviewed.csv"

DIFFICULTY_NUMBER = {
    "easy": 2,
    "medium": 3,
    "hard": 4,
}


def load_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def extract_precondition(note: str) -> str:
    for marker in ("建议题干", "需在题干", "题干"):
        index = note.find(marker)
        if index != -1:
            return note[index:].strip()
    return ""


def apply_tag_review(dry_run: bool) -> int:
    reviewed = {row["tag_id"]: row for row in load_csv(TAG_REVIEW_PATH)}
    with TAG_CSV_PATH.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        if "precondition_hint" not in fieldnames:
            fieldnames.append("precondition_hint")
        rows = list(reader)

    changed = 0
    for row in rows:
        tag_id = row.get("tag_id")
        review = reviewed.get(tag_id)
        if not review:
            continue
        row["description"] = review["new_description"]
        row["wrong_pattern"] = review["new_wrong_pattern"]
        row["generation_hint"] = review["new_generation_hint"]
        row["status"] = "reviewed"
        row["review_date"] = "2026-12-10"
        row["review_source"] = TAG_REVIEW_PATH.name
        row["precondition_hint"] = extract_precondition(review.get("review_note", ""))
        changed += 1

    if not dry_run:
        with TAG_CSV_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

        jsonl_rows = []
        for row in rows:
            jsonl_rows.append({key: value for key, value in row.items() if key})
        with TAG_JSONL_PATH.open("w", encoding="utf-8", newline="\n") as handle:
            for row in jsonl_rows:
                handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

    return changed


def apply_seed_review(dry_run: bool) -> int:
    reviewed = {row["question_id"]: row for row in load_csv(SEED_REVIEW_PATH)}
    with BANK_JSONL_PATH.open(encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle if line.strip()]

    changed = 0
    for row in rows:
        if row.get("source_type") != "seed":
            continue
        review = reviewed.get(row.get("question_id"))
        if not review:
            continue
        difficulty = review["suggested_difficulty"]
        row["difficulty"] = DIFFICULTY_NUMBER[difficulty]
        row["difficulty_level"] = difficulty
        row["bloom_level"] = review["suggested_bloom"]
        changed += 1

    if not dry_run:
        with BANK_JSONL_PATH.open("w", encoding="utf-8", newline="\n") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

    return changed


def apply_seed_csv_review(dry_run: bool) -> int:
    reviewed = {row["question_id"]: row for row in load_csv(SEED_REVIEW_PATH)}
    with BANK_CSV_PATH.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    changed = 0
    for row in rows:
        if row.get("source_type") != "seed":
            continue
        review = reviewed.get(row.get("question_id"))
        if not review:
            continue
        difficulty = review["suggested_difficulty"]
        row["difficulty"] = str(DIFFICULTY_NUMBER[difficulty])
        row["difficulty_level"] = difficulty
        row["bloom_level"] = review["suggested_bloom"]
        changed += 1

    if not dry_run:
        with BANK_CSV_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    return changed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    tag_count = apply_tag_review(args.dry_run)
    seed_jsonl_count = apply_seed_review(args.dry_run)
    seed_csv_count = apply_seed_csv_review(args.dry_run)
    print(f"tags_updated={tag_count}")
    print(f"seed_jsonl_updated={seed_jsonl_count}")
    print(f"seed_csv_updated={seed_csv_count}")
    print(f"dry_run={args.dry_run}")


if __name__ == "__main__":
    main()
