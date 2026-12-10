import argparse
import csv
import json
from pathlib import Path


BANK_PATH = Path("data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl")
CSV_PATH = Path("data/frozen/408/question_bank_v3/408_question_bank_v3.csv")
COMPATIBLE_PATH = Path(
    "data/frozen/408/question_bank_v3/408_question_bank_v3_dyh_mc_compatible.json"
)
PLACEHOLDER_REASON = "kg_rag_deterministic_fallback pending regeneration"


def question_id(record: dict) -> str:
    return str(record.get("question_id") or record.get("id") or "")


def patch_jsonl(dry_run: bool) -> int:
    with BANK_PATH.open(encoding="utf-8") as handle:
        records = [json.loads(line) for line in handle if line.strip()]

    changed = 0
    for record in records:
        if record.get("source_type") != "kg_rag_deterministic_fallback":
            continue
        if record.get("is_placeholder") is not True:
            record["is_placeholder"] = True
            changed += 1
        if record.get("placeholder_reason") != PLACEHOLDER_REASON:
            record["placeholder_reason"] = PLACEHOLDER_REASON

    if changed and not dry_run:
        with BANK_PATH.open("w", encoding="utf-8", newline="\n") as handle:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
    return changed


def patch_csv(dry_run: bool) -> int:
    with CSV_PATH.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        for field in ("is_placeholder", "placeholder_reason"):
            if field not in fieldnames:
                fieldnames.append(field)
        rows = list(reader)

    changed = 0
    for row in rows:
        if row.get("source_type") != "kg_rag_deterministic_fallback":
            continue
        if row.get("is_placeholder") != "true":
            row["is_placeholder"] = "true"
            changed += 1
        row["placeholder_reason"] = PLACEHOLDER_REASON

    if changed and not dry_run:
        with CSV_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    return changed


def patch_compatible(dry_run: bool) -> int:
    records = json.loads(COMPATIBLE_PATH.read_text(encoding="utf-8"))
    changed = 0
    for record in records:
        if record.get("source") != "kg_rag_deterministic_fallback":
            continue
        if record.get("is_placeholder") is not True:
            record["is_placeholder"] = True
            changed += 1
        record["placeholder_reason"] = PLACEHOLDER_REASON

    if changed and not dry_run:
        COMPATIBLE_PATH.write_text(
            json.dumps(records, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return changed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    changed = patch_jsonl(args.dry_run)
    changed_csv = patch_csv(args.dry_run)
    changed_compatible = patch_compatible(args.dry_run)
    print(f"jsonl_changed={changed}")
    print(f"csv_changed={changed_csv}")
    print(f"compatible_changed={changed_compatible}")
    print(f"placeholder_reason={PLACEHOLDER_REASON}")


if __name__ == "__main__":
    main()
