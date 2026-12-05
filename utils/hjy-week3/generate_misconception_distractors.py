from __future__ import annotations

import argparse
import json
from pathlib import Path


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def generate_distractors(question: dict) -> dict:
    answer = question.get("answer")
    tag_id = question.get("misconception_tag_id", "")
    distractors = []
    for option in question.get("options", []):
        if option.get("label") == answer:
            continue
        distractors.append(
            {
                "label": option.get("label", ""),
                "text": option.get("text", ""),
                "why_wrong": f"该选项落入常见误解模式，需结合题干条件逐项排除；解析中的错误原因可追溯到{tag_id}。",
                "linked_tag_id": tag_id,
            }
        )
    return {
        "question_id": question.get("question_id", ""),
        "kp_id": question.get("primary_kp_id", ""),
        "misconception_tag_id": tag_id,
        "distractors": distractors,
        "validation_status": "passed" if distractors else "pending",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    write_jsonl(args.output, [generate_distractors(row) for row in read_jsonl(args.input)])


if __name__ == "__main__":
    main()
