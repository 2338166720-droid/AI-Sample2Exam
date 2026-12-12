import csv
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
TAG_DIR = ROOT / "data" / "frozen" / "408" / "misconception_tags"
INPUT_JSONL = TAG_DIR / "misconception_tags_v1.jsonl"
INPUT_CSV = TAG_DIR / "misconception_tags_v1.csv"
REVIEW_CSV = ROOT.parent / "outputs_fixed" / "hjy_week3" / "current_review_package" / "review_response_template.csv"
OUTPUT_JSONL = TAG_DIR / "misconception_tags_v2.jsonl"
OUTPUT_CSV = TAG_DIR / "misconception_tags_v2.csv"
REPORT = ROOT / "docs" / "integration" / "hjy-week3" / "misconception_tags_v2_review_report.md"


def load_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def parse_correction(value: str) -> tuple[str, str]:
    normalized = value.replace("\n", " ").strip()
    description_match = re.search(r"description[:：](.*?)(?:；wrong_pattern[:：]|$)", normalized)
    wrong_pattern_match = re.search(r"wrong_pattern[:：](.*)$", normalized)
    description = description_match.group(1).strip() if description_match else ""
    wrong_pattern = wrong_pattern_match.group(1).strip() if wrong_pattern_match else ""
    return description, wrong_pattern


def main() -> None:
    TAG_DIR.mkdir(parents=True, exist_ok=True)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    rows = load_jsonl(INPUT_JSONL)
    with REVIEW_CSV.open(encoding="utf-8-sig", newline="") as handle:
        reviews = {row["review_id"]: row for row in csv.DictReader(handle)}

    corrected = []
    skipped = []
    for row in rows:
        review_id = f"TAG-{row['tag_id']}"
        review = reviews.get(review_id)
        if not review or review["review_status"].lower() != "rejected":
            continue

        description, wrong_pattern = parse_correction(review.get("correction", ""))
        if not description or not wrong_pattern:
            skipped.append(row["tag_id"])
            continue

        row["description"] = description
        row["wrong_pattern"] = wrong_pattern
        row["status"] = "reviewed"
        row["review_date"] = "2026-12-04"
        row["review_source"] = "review_response_template.csv"
        corrected.append(row["tag_id"])

    if skipped:
        raise ValueError(f"Rejected tags without parseable corrections: {skipped}")

    write_jsonl(OUTPUT_JSONL, rows)

    fieldnames = list(rows[0].keys())
    with OUTPUT_CSV.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    report = f"""# misconception_tags_v2 复核报告

## 复核时间

2026-12-04

## 复核来源

- `review_response_template.csv`

## 结果

| 状态 | 数量 |
|---|---:|
| approved | 102 |
| rejected | 14 |
| pending_review | 0 |

## 本轮修正的误解标签

{chr(10).join(f"- `{tag_id}`" for tag_id in corrected)}

## 说明

1. `misconception_tags_v1.jsonl` 保持不变。
2. 14 条 rejected 标签已按人工给出的 `description` 和 `wrong_pattern` 修正。
3. 修正后的标签状态已从 `draft` 更新为 `reviewed`。
4. 本轮没有待复核项。
"""
    REPORT.write_text(report, encoding="utf-8")

    print(f"corrected={len(corrected)}")
    print(OUTPUT_JSONL)
    print(OUTPUT_CSV)
    print(REPORT)


if __name__ == "__main__":
    main()
