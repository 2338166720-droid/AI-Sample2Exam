import argparse
import csv
import json
from pathlib import Path


PLACEHOLDER_IDS = {
    "GEN-408-V3F-003-KP-003",
    "GEN-408-V3F-059-KP-053",
    "GEN-408-V3F-077-KP-071",
    "GEN-408-V3F-002-KP-002",
    "GEN-408-V3F-016-KP-016",
    "GEN-408-V3F-030-KP-027",
    "GEN-408-V3F-046-KP-043",
    "GEN-408-V3F-095-KP-078",
    "GEN-408-V3F-105-KP-088",
}

JSONL_FILES = (
    "408_question_bank_v3.jsonl",
    "408_generated_questions_v3.jsonl",
    "408_generated_candidates_v3.jsonl",
)

ACTION_ITEM_IDS = {
    "R006",
    "R013",
    "R014",
    "R015",
    "R016",
    "R017",
    "R018",
    "R019",
    "R020",
    "R010",
    "R029",
}


def question_id(record: dict) -> str:
    return str(record.get("question_id") or record.get("id") or "")


def patch_record(record: dict) -> tuple[bool, list[str]]:
    changes: list[str] = []
    current_id = question_id(record)

    if current_id in PLACEHOLDER_IDS:
        if record.get("is_placeholder") is not True:
            record["is_placeholder"] = True
            changes.append("is_placeholder=true")
        if record.get("placeholder_reason") != "validator_sample_review_v1 real_issue":
            record["placeholder_reason"] = "validator_sample_review_v1 real_issue"
            changes.append("placeholder_reason")

    if current_id == "GEN-408-V3-000041" and record.get("analysis"):
        old = record["analysis"]
        new = old.replace("A 是发送窗口", "A 正确")
        if new != old:
            record["analysis"] = new
            changes.append("analysis: A 是发送窗口 -> A 正确")

    if current_id == "408-2019-002":
        old_text = record.get("explanation_text")
        new_text = str(old_text or "").replace("对于上图，我们发现", "根据树转二叉树的规则")
        if new_text != old_text:
            record["explanation_text"] = new_text
            changes.append("explanation_text: remove dangling image reference")

        old_html = record.get("explanation_html")
        new_html = str(old_html or "").replace("对于上图，我们发现", "根据树转二叉树的规则")
        if new_html != old_html:
            record["explanation_html"] = new_html
            changes.append("explanation_html: remove dangling image reference")

    return bool(changes), changes


def rewrite_jsonl(path: Path, dry_run: bool) -> tuple[int, dict[str, list[str]]]:
    records: list[dict] = []
    raw_lines: list[str] = []
    hits: dict[str, list[str]] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            raw_lines.append(line)
            record = json.loads(line)
            changed, changes = patch_record(record)
            if changed:
                hits[question_id(record)] = changes
            records.append(record)

    if hits and not dry_run:
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            for raw_line, record in zip(raw_lines, records):
                if question_id(record) in hits:
                    line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
                else:
                    line = raw_line.rstrip("\r\n")
                handle.write(line + "\n")
    return len(records), hits


def rewrite_csv(path: Path, dry_run: bool) -> tuple[int, int]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        for field in ("is_placeholder", "placeholder_reason"):
            if field not in fieldnames:
                fieldnames.append(field)
        rows = list(reader)

    hit_count = 0
    for row in rows:
        current_id = str(row.get("question_id") or "")
        if current_id in PLACEHOLDER_IDS:
            hit_count += 1
            row["is_placeholder"] = "true"
            row["placeholder_reason"] = "validator_sample_review_v1 real_issue"
        elif current_id == "GEN-408-V3-000041":
            hit_count += 1
            old = row.get("analysis") or ""
            row["analysis"] = old.replace("A 是发送窗口", "A 正确")
        elif current_id == "408-2019-002":
            hit_count += 1
            for field in ("analysis", "explanation_text", "explanation_html"):
                if field in row:
                    old = row.get(field) or ""
                    row[field] = old.replace("对于上图，我们发现", "根据树转二叉树的规则")

    if hit_count and not dry_run:
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    return len(rows), hit_count


def mark_action_items_completed(path: Path, dry_run: bool) -> int:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    changed = 0
    for row in rows:
        if row.get("review_id") not in ACTION_ITEM_IDS:
            continue
        if row.get("status") != "completed":
            row["status"] = "completed"
            changed += 1

    if changed and not dry_run:
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
    return changed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    base = Path("data/frozen/408/question_bank_v3")
    total_rows = 0
    total_hits = 0
    for name in JSONL_FILES:
        row_count, hits = rewrite_jsonl(base / name, args.dry_run)
        total_rows += row_count
        total_hits += len(hits)
        print(f"[jsonl] {name}: rows={row_count}, changed_records={len(hits)}")
        for question_id_value, changes in hits.items():
            print(f"  {question_id_value}: {', '.join(changes)}")

    row_count, hit_count = rewrite_csv(base / "408_question_bank_v3.csv", args.dry_run)
    total_rows += row_count
    total_hits += hit_count
    print(f"[csv] 408_question_bank_v3.csv: rows={row_count}, changed_records={hit_count}")
    action_count = mark_action_items_completed(
        Path("docs/integration/hjy-week4/pre_flight/validator_sample_action_items_v1.csv"),
        args.dry_run,
    )
    print(f"[actions] validator_sample_action_items_v1.csv: completed={action_count}")
    print(f"TOTAL_ROWS={total_rows} TOTAL_HITS={total_hits} DRY_RUN={args.dry_run}")


if __name__ == "__main__":
    main()
