# -*- coding: utf-8 -*-
"""按映射将 MCQuestion 占位题回填为 HJY 内部题库格式，并同步派生文件。

用途（步骤 G 三方复核）：
1. 读取 `placeholder_replacement_mapping.csv` 与 `placeholders_v1.jsonl`；
2. 把每道占位题转换成 `408_question_bank_v3.jsonl` 的内部格式
   （options 为 label/text 列表，validation_status 为 passed）；
3. 同步生成 CSV、dyh_mc_compatible JSON、metrics summary/CSV；
4. 默认只写入 `--output-dir` 下的验收副本，不修改冻结基线；
   确认后才使用 `--apply` 写回原路径。

约束：
- 默认保留 `is_placeholder=true`（前端仍按 184 展示）；
  `--mark-usable` 才会把占位标记去掉，需 HJY 明确同意后使用。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
BANK_PATH = ROOT_DIR / "data/frozen/408/question_bank_v3/408_question_bank_v3.jsonl"
CSV_PATH = ROOT_DIR / "data/frozen/408/question_bank_v3/408_question_bank_v3.csv"
COMPATIBLE_PATH = (
    ROOT_DIR / "data/frozen/408/question_bank_v3/408_question_bank_v3_dyh_mc_compatible.json"
)
SUMMARY_PATH = (
    ROOT_DIR / "data/frozen/408/question_bank_v3/408_generation_metrics_v3_summary.json"
)
METRICS_CSV_PATH = (
    ROOT_DIR / "data/frozen/408/question_bank_v3/408_generation_metrics_v3.csv"
)
TAGS_PATH = ROOT_DIR / "data/frozen/408/misconception_tags/misconception_tags_v2.csv"
MAPPING_PATH = ROOT_DIR / "data/placeholder_replacement_mapping.csv"
PLACEHOLDERS_PATH = ROOT_DIR / "data/placeholders_v1.jsonl"

DIFFICULTY_VALUE = {"easy": 2, "medium": 3, "hard": 4}
DIFFICULTY_ORDER = ("easy", "medium", "hard")
BLOOM_ORDER = ("remember", "understand", "apply", "analyze", "evaluate", "create")
ANSWER_ORDER = ("A", "B", "C", "D")
IMAGE_HINTS = ("上图", "下图", "如图", "见图", "图所示", "见上图", "见下图")
PLACEHOLDER_REASON = "llm_regenerated_candidate_pending_review"


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ordered_counts(values: list[str], order: tuple[str, ...]) -> dict[str, int]:
    counts = Counter(values)
    return {key: counts[key] for key in order if counts[key]}


def bank_record(replacement: dict[str, Any]) -> dict[str, Any]:
    options = replacement.get("options") or {}
    difficulty_level = str(replacement.get("difficulty") or "medium").lower()
    return {
        "question_id": replacement["question_id"],
        "subject": replacement.get("subject") or "",
        "question_type": "single_choice",
        "stem": replacement.get("stem") or "",
        "options": [
            {"label": label, "text": str(options.get(label, ""))}
            for label in ANSWER_ORDER
        ],
        "answer": replacement.get("answer") or "",
        "analysis": replacement.get("analysis") or "",
        "primary_kp_id": replacement.get("primary_kp_id") or "",
        "primary_kp_name": replacement.get("knowledge_point") or "",
        "bloom_level": replacement.get("bloom_level") or "understand",
        "difficulty": DIFFICULTY_VALUE.get(difficulty_level, 3),
        "difficulty_level": difficulty_level,
        "misconception_tag_id": replacement.get("misconception_tag_id") or "",
        "misconception_tag": replacement.get("misconception_tag") or "",
        "generation_status": "passed",
        "validation_status": "passed",
        "source_type": "llm_generated",
        "request_id": (replacement.get("generation_trace") or {}).get("request_id") or "",
        "generation_trace": replacement.get("generation_trace") or {},
        "is_placeholder": True,
        "placeholder_reason": replacement.get("placeholder_reason") or PLACEHOLDER_REASON,
    }


def compatible_record(replacement: dict[str, Any]) -> dict[str, Any]:
    options = replacement.get("options") or {}
    return {
        "question_id": replacement["question_id"],
        "question_type": "single_choice",
        "stem": replacement.get("stem") or "",
        "options": {label: str(options.get(label, "")) for label in ANSWER_ORDER},
        "answer": replacement.get("answer") or "",
        "knowledge_point": replacement.get("knowledge_point") or "",
        "difficulty": replacement.get("difficulty") or "medium",
        "bloom_level": replacement.get("bloom_level") or "understand",
        "misconception_tag": replacement.get("misconception_tag"),
        "analysis": replacement.get("analysis"),
        "source": "llm_generated",
        "source_type": "llm_generated",
        "is_placeholder": True,
        "placeholder_reason": replacement.get("placeholder_reason") or PLACEHOLDER_REASON,
    }


def csv_row(replacement: dict[str, Any]) -> dict[str, str]:
    record = bank_record(replacement)
    return {
        "question_id": record["question_id"],
        "subject": record["subject"],
        "question_type": record["question_type"],
        "stem": record["stem"],
        "options": json.dumps(record["options"], ensure_ascii=False),
        "answer": record["answer"],
        "analysis": record["analysis"],
        "primary_kp_id": record["primary_kp_id"],
        "primary_kp_name": record["primary_kp_name"],
        "bloom_level": record["bloom_level"],
        "difficulty": str(record["difficulty"]),
        "difficulty_level": record["difficulty_level"],
        "misconception_tag_id": record["misconception_tag_id"],
        "misconception_tag": record["misconception_tag"],
        "generation_status": record["generation_status"],
        "validation_status": record["validation_status"],
        "source_type": record["source_type"],
        "is_placeholder": "true",
        "placeholder_reason": record["placeholder_reason"],
    }


def draft_tag_ids() -> set[str]:
    if not TAGS_PATH.exists():
        return set()
    with TAGS_PATH.open(encoding="utf-8-sig", newline="") as handle:
        return {
            row["tag_id"]
            for row in csv.DictReader(handle)
            if row.get("status") == "draft"
        }


def build_summary(bank: list[dict[str, Any]], source_path: Path) -> dict[str, Any]:
    total = len(bank)
    placeholders = sum(bool(row.get("is_placeholder")) for row in bank)
    validation_passed = sum(row.get("validation_status") == "passed" for row in bank)
    generated = [row for row in bank if row.get("source_type") != "seed"]
    generated_passed = sum(row.get("generation_status") == "passed" for row in generated)
    analysis_lengths = [
        len(str(row.get("analysis") or row.get("explanation_text") or ""))
        for row in bank
    ]
    drafts = draft_tag_ids()
    warning_count = sum(
        any(
            hint
            in (
                str(row.get("stem") or row.get("stem_text") or "")
                + str(row.get("analysis") or row.get("explanation_text") or "")
            )
            for hint in IMAGE_HINTS
        )
        and not row.get("images")
        for row in bank
    )
    notice_count = sum(row.get("misconception_tag_id") in drafts for row in bank)
    return {
        "baseline_version": "v3.3_unified_baseline",
        "version": "v3.3",
        "panel": "题库质量指标面板",
        "source_dataset": str(source_path).replace("\\", "/"),
        "source_dataset_sha256": sha256(source_path),
        "total_questions": total,
        "available_questions": total - placeholders,
        "placeholder_count": placeholders,
        "validation_pass_rate": round(validation_passed / total, 4) if total else 0,
        "generation_request_success_rate": (
            round(generated_passed / len(generated), 4) if generated else 0
        ),
        "knowledge_point_coverage": len(
            {row.get("primary_kp_id") for row in bank if row.get("primary_kp_id")}
        ),
        "difficulty_distribution": ordered_counts(
            [str(row.get("difficulty_level") or "unlabeled") for row in bank],
            (*DIFFICULTY_ORDER, "unlabeled"),
        ),
        "subject_distribution": dict(
            sorted(Counter(str(row.get("subject") or "unlabeled") for row in bank).items())
        ),
        "bloom_distribution": ordered_counts(
            [str(row.get("bloom_level") or "unlabeled") for row in bank],
            (*BLOOM_ORDER, "unlabeled"),
        ),
        "answer_distribution": ordered_counts(
            [str(row.get("answer") or "unlabeled") for row in bank],
            (*ANSWER_ORDER, "unlabeled"),
        ),
        "source_type_distribution": dict(
            sorted(Counter(str(row.get("source_type") or "unlabeled") for row in bank).items())
        ),
        "question_type_distribution": dict(
            sorted(Counter(str(row.get("question_type") or "unlabeled") for row in bank).items())
        ),
        "warning_count": warning_count,
        "notice_count": notice_count,
        "avg_analysis_length": round(sum(analysis_lengths) / total, 2) if total else 0,
        "min_analysis_length": min(analysis_lengths) if analysis_lengths else 0,
        "max_analysis_length": max(analysis_lengths) if analysis_lengths else 0,
        "knowledge_point_counts": [
            {"primary_kp_id": key, "count": value}
            for key, value in sorted(
                Counter(row.get("primary_kp_id") or "unlabeled" for row in bank).items()
            )
        ],
    }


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
            {"dimension": "总量", "value": "questions", "count": str(summary["total_questions"])},
            {"dimension": "总量", "value": "available", "count": str(summary["available_questions"])},
            {"dimension": "总量", "value": "placeholder", "count": str(summary["placeholder_count"])},
        ]
    )
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["dimension", "value", "count"], lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


def backfill(
    bank: list[dict[str, Any]],
    mapping: dict[str, str],
    placeholders: dict[str, dict[str, Any]],
    csv_rows: list[dict[str, str]],
    compatible: list[dict[str, Any]],
    mark_usable: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, str]], list[dict[str, Any]], list[str]]:
    errors: list[str] = []
    bank_index = {str(row.get("question_id") or ""): index for index, row in enumerate(bank)}
    csv_index = {str(row.get("question_id") or ""): index for index, row in enumerate(csv_rows)}
    compatible_index = {
        str(row.get("question_id") or ""): index for index, row in enumerate(compatible)
    }
    for source_id, final_id in mapping.items():
        if source_id not in bank_index:
            errors.append(f"映射源题号不在基线：{source_id}")
            continue
        replacement = placeholders.get(final_id)
        if replacement is None:
            errors.append(f"映射目标题号不在占位题集：{final_id}")
            continue
        new_bank = bank_record(replacement)
        new_csv = csv_row(replacement)
        new_compatible = compatible_record(replacement)
        if mark_usable:
            new_bank["is_placeholder"] = False
            new_bank["placeholder_reason"] = None
            new_csv["is_placeholder"] = "false"
            new_csv["placeholder_reason"] = ""
            new_compatible["is_placeholder"] = False
            new_compatible["placeholder_reason"] = None
        bank[bank_index[source_id]] = new_bank
        if source_id in csv_index:
            csv_rows[csv_index[source_id]] = new_csv
        else:
            errors.append(f"CSV 中缺少源题号：{source_id}")
        if source_id in compatible_index:
            compatible[compatible_index[source_id]] = new_compatible
        else:
            errors.append(f"兼容库中缺少源题号：{source_id}")
    return bank, csv_rows, compatible, errors


def main() -> None:
    parser = argparse.ArgumentParser(description="按映射回填占位题并同步 HJY 题库派生文件")
    parser.add_argument("--bank", default=str(BANK_PATH))
    parser.add_argument("--csv", default=str(CSV_PATH))
    parser.add_argument("--compatible", default=str(COMPATIBLE_PATH))
    parser.add_argument("--summary", default=str(SUMMARY_PATH))
    parser.add_argument("--metrics-csv", default=str(METRICS_CSV_PATH))
    parser.add_argument("--mapping", default=str(MAPPING_PATH))
    parser.add_argument("--placeholders", default=str(PLACEHOLDERS_PATH))
    parser.add_argument("--output-dir", default="data/runtime/week4/backfill_review")
    parser.add_argument("--apply", action="store_true", help="写回原路径；默认只写验收副本")
    parser.add_argument("--mark-usable", action="store_true", help="去掉 is_placeholder（需 HJY 同意）")
    args = parser.parse_args()

    bank = load_jsonl(Path(args.bank))
    compatible = json.loads(Path(args.compatible).read_text(encoding="utf-8-sig"))
    with Path(args.csv).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        csv_rows = list(reader)
    mapping = {
        row["source_question_id"]: row["final_question_id"]
        for row in csv.DictReader(Path(args.mapping).open(encoding="utf-8-sig"))
    }
    placeholders = {
        row["question_id"]: row for row in load_jsonl(Path(args.placeholders))
    }

    bank, csv_rows, compatible, errors = backfill(
        bank, mapping, placeholders, csv_rows, compatible, args.mark_usable
    )
    if errors:
        raise SystemExit("回填失败：\n" + "\n".join(errors[:20]))
    if len(bank) != 300 or len({row.get("question_id") for row in bank}) != 300:
        raise SystemExit(f"回填后题库异常：{len(bank)} 题")
    if len(csv_rows) != 300 or len(compatible) != 300:
        raise SystemExit(f"派生文件数量异常：csv={len(csv_rows)} compatible={len(compatible)}")

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_bank = out_dir / "408_question_bank_v3.jsonl"
    out_csv = out_dir / "408_question_bank_v3.csv"
    out_compatible = out_dir / "408_question_bank_v3_dyh_mc_compatible.json"
    out_summary = out_dir / "408_generation_metrics_v3_summary.json"
    out_metrics = out_dir / "408_generation_metrics_v3.csv"

    write_jsonl(out_bank, bank)
    with out_csv.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(csv_rows)
    out_compatible.write_text(
        json.dumps(compatible, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    summary_source = Path(args.bank) if args.apply else out_bank
    summary = build_summary(bank, summary_source)
    out_summary.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    write_metrics_csv(out_metrics, summary)

    if args.apply:
        write_jsonl(Path(args.bank), bank)
        with Path(args.csv).open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
            writer.writeheader()
            writer.writerows(csv_rows)
        Path(args.compatible).write_text(
            json.dumps(compatible, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        summary = build_summary(bank, Path(args.bank))
        Path(args.summary).write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        write_metrics_csv(Path(args.metrics_csv), summary)

    print(
        f"backfilled={len(mapping)} total={len(bank)} placeholders="
        f"{sum(bool(row.get('is_placeholder')) for row in bank)} "
        f"mark_usable={args.mark_usable} output={out_dir} apply={args.apply}"
    )


if __name__ == "__main__":
    main()
