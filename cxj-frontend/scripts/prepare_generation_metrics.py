#!/usr/bin/env python3
"""Convert the v3 frontend question CSV into a machine-readable JSONL file."""

from __future__ import annotations

import csv
import json
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = REPO_ROOT / "data" / "frozen" / "408" / "generated_questions"
SOURCE = DATA_ROOT / "408_question_bank_v3.csv"
TARGET = DATA_ROOT / "kg_rag_generated_questions_v3_2_frozen.jsonl"


def main() -> None:
    with SOURCE.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 300:
        raise RuntimeError(f"Expected 300 rows, found {len(rows)}")

    output = []
    for row in rows:
        item = dict(row)
        item["options"] = json.loads(item.get("options") or "[]")
        output.append(item)

    with TARGET.open("w", encoding="utf-8") as handle:
        for item in output:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
    print(json.dumps({"source_rows": len(rows), "output": str(TARGET.relative_to(REPO_ROOT))}))


if __name__ == "__main__":
    main()
