import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path("data/frozen/408/question_bank_v3")
REPORT_DIR = Path("docs/integration/hjy-week4/pre_flight")
SUMMARY_FILE = ROOT / "408_generation_metrics_v3_summary.json"

REQUIRED_JSONL_FIELD_GROUPS = (
    ("question_id",),
    ("question_type",),
    ("stem", "stem_text"),
    ("options",),
    ("answer",),
    ("analysis", "explanation_text"),
    ("primary_kp_id",),
    ("primary_kp_name",),
    ("validation_status",),
    ("source_type",),
)

REQUIRED_MC_FIELDS = (
    "question_id",
    "question_type",
    "stem",
    "options",
    "answer",
    "knowledge_point",
    "difficulty",
    "bloom_level",
    "analysis",
    "source",
)

PLACEHOLDER_IDS = {
    "GEN-408-V3F-002-KP-002",
    "GEN-408-V3F-003-KP-003",
    "GEN-408-V3F-016-KP-016",
    "GEN-408-V3F-030-KP-027",
    "GEN-408-V3F-046-KP-043",
    "GEN-408-V3F-059-KP-053",
    "GEN-408-V3F-077-KP-071",
    "GEN-408-V3F-095-KP-078",
}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def record_id(record: dict[str, Any]) -> str:
    return str(record.get("question_id") or record.get("id") or "")


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def missing_fields(
    records: list[dict[str, Any]],
    field_groups: tuple[tuple[str, ...], ...],
) -> list[str]:
    issues: list[str] = []
    for record in records:
        absent = [
            "|".join(group)
            for group in field_groups
            if all(record.get(field) in (None, "", []) for field in group)
        ]
        if absent:
            issues.append(f"{record_id(record)}: {','.join(absent)}")
    return issues


def structural_issues(records: list[dict[str, Any]]) -> list[str]:
    issues: list[str] = []
    for record in records:
        question_id = record_id(record)
        options = record.get("options")
        if not isinstance(options, list) or len(options) != 4:
            issues.append(f"{question_id}: options 数量不为 4")
            continue
        labels = [str(item.get("label") or "") for item in options]
        if set(labels) != {"A", "B", "C", "D"}:
            issues.append(f"{question_id}: 选项标签不是 A/B/C/D 集合")
        texts = [str(item.get("text") or "") for item in options]
        if any(not text for text in texts):
            issues.append(f"{question_id}: 存在空选项")
        if record.get("answer") not in labels:
            issues.append(f"{question_id}: answer 不在选项中")
    return issues


def audit() -> dict[str, Any]:
    bank_path = ROOT / "408_question_bank_v3.jsonl"
    csv_path = ROOT / "408_question_bank_v3.csv"
    compatible_path = ROOT / "408_question_bank_v3_dyh_mc_compatible.json"

    bank = load_jsonl(bank_path)
    ids = [record_id(record) for record in bank]
    placeholder_ids = [question_id for question_id in ids if any(
        record_id(record) == question_id and record.get("is_placeholder") is True
        for record in bank
    )]

    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        csv_rows = list(reader)
        csv_fields = list(reader.fieldnames or [])

    compatible = json.loads(compatible_path.read_text(encoding="utf-8"))
    compatible_ids = [str(record.get("question_id") or "") for record in compatible]
    compatible_by_id = {
        str(record.get("question_id") or ""): record for record in compatible
    }
    summary = (
        json.loads(SUMMARY_FILE.read_text(encoding="utf-8-sig"))
        if SUMMARY_FILE.exists()
        else {}
    )

    missing_jsonl = missing_fields(bank, REQUIRED_JSONL_FIELD_GROUPS)
    structural = structural_issues(bank)
    missing_compatible = missing_fields(
        compatible,
        tuple((field,) for field in REQUIRED_MC_FIELDS),
    )
    placeholder_mismatch = sorted(set(placeholder_ids) ^ PLACEHOLDER_IDS)

    subject_counts = Counter(str(record.get("subject") or "unknown") for record in bank)
    source_counts = Counter(str(record.get("source_type") or "unknown") for record in bank)
    type_counts = Counter(str(record.get("question_type") or "unknown") for record in bank)
    difficulty_counts = Counter(
        str(record.get("difficulty_level") or "unlabeled") for record in bank
    )
    bloom_counts = Counter(
        str(record.get("bloom_level") or "unlabeled") for record in bank
    )
    answer_counts = Counter(str(record.get("answer") or "unlabeled") for record in bank)

    checks = {
        "bank_exists": bank_path.exists(),
        "csv_exists": csv_path.exists(),
        "compatible_exists": compatible_path.exists(),
        "bank_total_300": len(bank) == 300,
        "bank_unique_ids_300": len(set(ids)) == 300,
        "csv_total_300": len(csv_rows) == 300,
        "compatible_total_300": len(compatible) == 300,
        "compatible_unique_ids_300": len(set(compatible_ids)) == 300,
        "all_validation_passed": all(record.get("validation_status") == "passed" for record in bank),
        "fallback_all_placeholder": all(
            record.get("is_placeholder") is True
            for record in bank
            if record.get("source_type") == "kg_rag_deterministic_fallback"
        ),
        "fallback_placeholder_count_116": len(placeholder_ids) == 116,
        "csv_placeholder_columns": {"is_placeholder", "placeholder_reason"}.issubset(csv_fields),
        "no_missing_required_jsonl_fields": not missing_jsonl,
        "no_structural_issues": not structural,
        "no_missing_required_mc_fields": not missing_compatible,
        "compatible_single_choice": all(record.get("question_type") == "single_choice" for record in compatible),
        "summary_exists": bool(summary),
        "summary_baseline_version_v3_3": (
            summary.get("baseline_version") == "v3.3_unified_baseline"
        ),
        "summary_total_matches_bank": summary.get("total_questions") == len(bank),
        "summary_available_matches_bank": (
            summary.get("available_questions") == len(bank) - len(placeholder_ids)
        ),
        "summary_placeholder_matches_bank": (
            summary.get("placeholder_count") == len(placeholder_ids)
        ),
        "summary_source_hash_matches_bank": (
            summary.get("source_dataset_sha256") == file_sha256(bank_path)
        ),
        "summary_difficulty_matches_bank": (
            summary.get("difficulty_distribution")
            == {key: difficulty_counts[key] for key in sorted(difficulty_counts)}
        ),
        "summary_bloom_matches_bank": (
            summary.get("bloom_distribution")
            == {key: bloom_counts[key] for key in sorted(bloom_counts)}
        ),
        "summary_source_matches_bank": (
            summary.get("source_type_distribution")
            == {key: source_counts[key] for key in sorted(source_counts)}
        ),
        "summary_answer_matches_bank": (
            summary.get("answer_distribution")
            == {key: answer_counts[key] for key in sorted(answer_counts)}
        ),
        "summary_question_type_matches_bank": (
            summary.get("question_type_distribution")
            == {key: type_counts[key] for key in sorted(type_counts)}
        ),
        "bank_all_single_choice": all(
            record.get("question_type") == "single_choice" for record in bank
        ),
        "bank_all_difficulty_labeled": all(
            record.get("difficulty_level") in {"easy", "medium", "hard"}
            for record in bank
        ),
        "bank_all_bloom_labeled": all(
            record.get("bloom_level")
            in {"remember", "understand", "apply", "analyze", "evaluate", "create"}
            for record in bank
        ),
        "compatible_placeholder_flags_match_bank": all(
            bool(compatible_by_id.get(record_id(record), {}).get("is_placeholder"))
            == bool(record.get("is_placeholder"))
            for record in bank
        ),
    }

    result = {
        "generated_at": "2026-12-11",
        "scope": "HJY independent data baseline audit",
        "files": {
            "bank": str(bank_path),
            "csv": str(csv_path),
            "compatible": str(compatible_path),
        },
        "checks": checks,
        "issues": {
            "missing_required_jsonl_fields": missing_jsonl,
            "structural_issues": structural,
            "missing_required_mc_fields": missing_compatible,
        },
        "metrics": {
            "bank_total": len(bank),
            "bank_unique_ids": len(set(ids)),
            "validation_passed": sum(record.get("validation_status") == "passed" for record in bank),
            "placeholder_total": len(placeholder_ids),
            "csv_total": len(csv_rows),
            "csv_unique_ids": len({row.get("question_id") for row in csv_rows}),
            "compatible_total": len(compatible),
            "compatible_unique_ids": len(set(compatible_ids)),
            "subject_counts": dict(sorted(subject_counts.items())),
            "source_type_counts": dict(sorted(source_counts.items())),
            "question_type_counts": dict(sorted(type_counts.items())),
            "difficulty_counts": dict(sorted(difficulty_counts.items())),
            "bloom_counts": dict(sorted(bloom_counts.items())),
            "summary_baseline_version": summary.get("baseline_version"),
        },
    }
    return result


def render_markdown(result: dict[str, Any]) -> str:
    checks = result["checks"]
    metrics = result["metrics"]
    passed = all(checks.values())
    lines = [
        "# HJY 独立数据基线审计 v1",
        "",
        "审计日期：2026-12-11",
        "",
        "范围：`data/frozen/408/question_bank_v3/`",
        "",
        "> 本报告只检查当前数据基线本身，不包含邓誉华的 validator 重跑结果和陈星洁的前端展示结果。",
        "",
        "## 审计结论",
        "",
        f"**{'通过' if passed else '未通过'}**",
        "",
        "## 检查项",
        "",
        "| 检查项 | 结果 |",
        "| --- | --- |",
    ]
    for name, value in checks.items():
        lines.append(f"| {name} | {'通过' if value else '不通过'} |")

    lines.extend(
        [
            "",
            "## 基础指标",
            "",
            "| 指标 | 数量 |",
            "| --- | ---: |",
            f"| 主库总题数 | {metrics['bank_total']} |",
            f"| 主库唯一 ID | {metrics['bank_unique_ids']} |",
            f"| validation_status=passed | {metrics['validation_passed']} |",
            f"| is_placeholder=true | {metrics['placeholder_total']} |",
            f"| CSV 总题数 | {metrics['csv_total']} |",
            f"| CSV 唯一 ID | {metrics['csv_unique_ids']} |",
            f"| 兼容库总题数 | {metrics['compatible_total']} |",
            f"| 兼容库唯一 ID | {metrics['compatible_unique_ids']} |",
            "",
            "## 分布",
            "",
            "### subject",
            "",
            "| subject | 数量 |",
            "| --- | ---: |",
        ]
    )
    for key, value in metrics["subject_counts"].items():
        lines.append(f"| {key} | {value} |")
    lines.extend(["", "### source_type", "", "| source_type | 数量 |", "| --- | ---: |"])
    for key, value in metrics["source_type_counts"].items():
        lines.append(f"| {key} | {value} |")
    lines.extend(["", "### question_type", "", "| question_type | 数量 |", "| --- | ---: |"])
    for key, value in metrics["question_type_counts"].items():
        lines.append(f"| {key} | {value} |")
    lines.extend(
        [
            "",
            "## 不进入本报告判定的事项",
            "",
            "- validator 误报修复结果",
            "- 前端 300 题展示结果",
            "- LLM 试点是否可以开始",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    result = audit()
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "hjy_independent_audit_v1.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (REPORT_DIR / "hjy_independent_audit_v1.md").write_text(
        render_markdown(result),
        encoding="utf-8",
    )
    print(f"audit_passed={all(result['checks'].values())}")


if __name__ == "__main__":
    main()
