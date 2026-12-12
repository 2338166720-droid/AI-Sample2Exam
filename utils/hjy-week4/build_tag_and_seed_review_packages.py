import csv
import json
from collections import defaultdict
from pathlib import Path


ROOT = Path("data/frozen/408")
REVIEW_DIR = ROOT / "review"
TAG_PATH = ROOT / "misconception_tags" / "misconception_tags_v2.csv"
BANK_PATH = ROOT / "question_bank_v3" / "408_question_bank_v3.jsonl"


def load_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def options_text(options: list[dict] | None) -> str:
    if not options:
        return ""
    return " | ".join(f"{item.get('label', '')}. {item.get('text', '')}" for item in options)


def build_tag_package() -> None:
    with TAG_PATH.open(encoding="utf-8-sig", newline="") as handle:
        tags = list(csv.DictReader(handle))

    questions = load_jsonl(BANK_PATH)
    fallback_questions = [
        question
        for question in questions
        if question.get("source_type") == "kg_rag_deterministic_fallback"
    ]
    grouped = defaultdict(list)
    for question in fallback_questions:
        grouped[question.get("misconception_tag_id")].append(question)

    output_path = REVIEW_DIR / "draft_tag_review_package_v1.csv"
    fieldnames = [
        "tag_id",
        "tag_name",
        "subject",
        "kp_id",
        "kp_name",
        "current_description",
        "current_wrong_pattern",
        "current_generation_hint",
        "question_count",
        "question_ids",
        "representative_question_id",
        "representative_stem",
        "representative_options",
        "representative_answer",
        "representative_analysis",
        "review_status",
        "reviewer",
        "new_description",
        "new_wrong_pattern",
        "new_generation_hint",
        "review_note",
    ]
    with output_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for tag in tags:
            tag_id = tag.get("tag_id")
            if tag.get("status") != "draft" or tag_id not in grouped:
                continue
            related = grouped[tag_id]
            representative = related[0]
            writer.writerow(
                {
                    "tag_id": tag_id,
                    "tag_name": tag.get("tag_name", ""),
                    "subject": tag.get("subject", ""),
                    "kp_id": tag.get("kp_id", ""),
                    "kp_name": tag.get("kp_name", ""),
                    "current_description": tag.get("description", ""),
                    "current_wrong_pattern": tag.get("wrong_pattern", ""),
                    "current_generation_hint": tag.get("generation_hint", ""),
                    "question_count": len(related),
                    "question_ids": ";".join(q.get("question_id", "") for q in related),
                    "representative_question_id": representative.get("question_id", ""),
                    "representative_stem": representative.get("stem", ""),
                    "representative_options": options_text(representative.get("options")),
                    "representative_answer": representative.get("answer", ""),
                    "representative_analysis": representative.get("analysis", ""),
                    "review_status": "pending",
                    "reviewer": "",
                    "new_description": "",
                    "new_wrong_pattern": "",
                    "new_generation_hint": "",
                    "review_note": "",
                }
            )


def build_seed_package() -> None:
    questions = load_jsonl(BANK_PATH)
    seeds = [question for question in questions if question.get("source_type") == "seed"]
    output_path = REVIEW_DIR / "seed_metadata_review_package_v1.csv"
    fieldnames = [
        "question_id",
        "year",
        "question_number",
        "subject",
        "primary_kp_id",
        "primary_kp_name",
        "stem",
        "options",
        "answer",
        "analysis",
        "current_difficulty",
        "current_bloom",
        "difficulty_status",
        "bloom_status",
        "suggested_difficulty",
        "suggested_bloom",
        "reviewer",
        "review_note",
    ]
    with output_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for question in seeds:
            writer.writerow(
                {
                    "question_id": question.get("question_id", ""),
                    "year": question.get("year", ""),
                    "question_number": question.get("question_number", ""),
                    "subject": question.get("subject", ""),
                    "primary_kp_id": question.get("primary_kp_id", ""),
                    "primary_kp_name": question.get("primary_kp_name", ""),
                    "stem": question.get("stem_text", ""),
                    "options": options_text(question.get("options")),
                    "answer": question.get("answer", ""),
                    "analysis": question.get("explanation_text", ""),
                    "current_difficulty": question.get("difficulty") or "",
                    "current_bloom": question.get("bloom_level") or "",
                    "difficulty_status": "unlabeled",
                    "bloom_status": "unlabeled",
                    "suggested_difficulty": "",
                    "suggested_bloom": "",
                    "reviewer": "",
                    "review_note": "",
                }
            )


def build_readme() -> None:
    output_path = REVIEW_DIR / "README.md"
    output_path.write_text(
        """# 标签与种子题元数据复核包 v1\n\n## 文件\n\n- `draft_tag_review_package_v1.csv`：92 个回退题实际使用的 draft 标签。\n- `seed_metadata_review_package_v1.csv`：100 道种子题的难度 / Bloom 标注复核表。\n\n## 使用方式\n\n1. `draft_tag_review_package_v1.csv`：补齐 `new_description`、`new_wrong_pattern`、`new_generation_hint`、`review_note`，并填 `reviewer`。\n2. `seed_metadata_review_package_v1.csv`：补齐 `suggested_difficulty`、`suggested_bloom`，并填 `reviewer`。\n3. 复核完成后把两个 CSV 回填给 HJY，再统一入库。\n""",
        encoding="utf-8",
    )


def main() -> None:
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    build_tag_package()
    build_seed_package()
    build_readme()
    print(f"tag_package={REVIEW_DIR / 'draft_tag_review_package_v1.csv'}")
    print(f"seed_package={REVIEW_DIR / 'seed_metadata_review_package_v1.csv'}")


if __name__ == "__main__":
    main()
