from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any


GROUPS = (
    "no_blueprint",
    "no_validation",
    "no_kg",
    "no_misconception_tag",
)

RATE_FIELDS = (
    "generation_success",
    "validation_passed",
    "answer_unique",
    "knowledge_point_hit",
    "distractor_traceable",
)

MEAN_FIELDS = ("teacher_acceptance", "latency_ms")


def load_rows(path: str | Path) -> list[dict[str, Any]]:
    rows = []
    with Path(path).open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"第 {line_number} 行不是有效 JSON: {exc}") from exc
            if row.get("group") not in GROUPS:
                raise ValueError(
                    f"第 {line_number} 行 group 必须是 {', '.join(GROUPS)}"
                )
            rows.append(row)
    return rows


def summarize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row["group"]].append(row)
    output = []
    for group in GROUPS:
        group_rows = grouped.get(group, [])
        summary: dict[str, Any] = {
            "group": group,
            "sample_count": len(group_rows),
        }
        for field in RATE_FIELDS:
            values = [
                bool(row[field])
                for row in group_rows
                if field in row and row[field] is not None
            ]
            summary[field] = (
                round(sum(values) / len(values), 4) if values else None
            )
        for field in MEAN_FIELDS:
            values = [
                float(row[field])
                for row in group_rows
                if row.get(field) is not None
            ]
            summary[field] = (
                round(sum(values) / len(values), 4) if values else None
            )
        output.append(summary)
    return output


def write_csv(rows: list[dict[str, Any]], stream) -> None:
    fields = [
        "group",
        "sample_count",
        *RATE_FIELDS,
        *MEAN_FIELDS,
    ]
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="汇总四组消融实验 JSONL")
    parser.add_argument("input_jsonl")
    parser.add_argument("--output", help="CSV 输出路径；省略时写入标准输出")
    args = parser.parse_args()
    rows = summarize(load_rows(args.input_jsonl))
    if args.output:
        with Path(args.output).open("w", encoding="utf-8-sig", newline="") as handle:
            write_csv(rows, handle)
    else:
        write_csv(rows, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

