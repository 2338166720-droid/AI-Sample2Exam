"""MVP P0 baseline checker.

Validates the frozen question bank, placeholder filtering, the 60-question MVP
subset, and the runtime QuestionBank filter behaviour against the P0/P1
contract published by HJY.

Usage:
    venv/Scripts/python.exe scripts/check_mvp_baseline.py
    venv/Scripts/python.exe scripts/check_mvp_baseline.py --json-out ... --md-out ...

Exit code is 0 when no FAIL check exists. WARN checks are reported but do not
fail the command.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
FROZEN_DIR = ROOT_DIR / "data" / "frozen" / "408"
DEFAULT_BANK = (
    FROZEN_DIR
    / "v3.3_unified_baseline_release"
    / "408_question_bank_v3.jsonl"
)
DEFAULT_PLACEHOLDER_CSV = (
    FROZEN_DIR / "question_bank_v3" / "placeholder_question_ids_v1.csv"
)
DEFAULT_SUBSET = (
    ROOT_DIR
    / "docs"
    / "integration"
    / "hjy-week4"
    / "mvp"
    / "mvp_question_subset_v1.jsonl"
)
CONTRACT_CANDIDATES = (
    ROOT_DIR
    / "docs"
    / "integration"
    / "hjy-week4"
    / "mvp"
    / "mvp_contract_hjy_to_dyh_cxj_v1.md",
    ROOT_DIR / "mvp" / "mvp_contract_hjy_to_dyh_cxj_v1.md",
)
BASELINE_DECISION_CANDIDATES = (
    ROOT_DIR
    / "docs"
    / "integration"
    / "hjy-week4"
    / "mvp"
    / "mvp_baseline_decision_v1.md",
    ROOT_DIR / "mvp" / "mvp_baseline_decision_v1.md",
)

EXPECTED_TOTAL = 300
EXPECTED_PLACEHOLDER = 116
EXPECTED_USABLE = 184
EXPECTED_SOURCE = {"seed": 100, "kg_rag_generated": 84}
EXPECTED_FALLBACK = 116
EXPECTED_SUBSET_TOTAL = 60
EXPECTED_SUBJECTS = {
    "数据结构": 15,
    "计算机组成原理": 15,
    "操作系统": 15,
    "计算机网络": 15,
}
EXPECTED_DIFFICULTY = {"easy": 16, "medium": 32, "hard": 12}
EXPECTED_BLOOM = {
    "remember": 2,
    "understand": 23,
    "apply": 25,
    "analyze": 10,
}
EXPECTED_SUBSET_SOURCE = {"seed": 51, "kg_rag_generated": 9}


@dataclass
class Check:
    section: str
    name: str
    status: str
    expected: Any
    actual: Any
    detail: str = ""

    @property
    def passed(self) -> bool:
        return self.status != "FAIL"


@dataclass
class Report:
    checks: list[Check] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def add(
        self,
        section: str,
        name: str,
        expected: Any,
        actual: Any,
        *,
        status: str | None = None,
        detail: str = "",
    ) -> None:
        if status is None:
            status = "PASS" if actual == expected else "FAIL"
        self.checks.append(
            Check(section, name, status, expected, actual, detail)
        )

    def warn(self, section: str, name: str, expected: Any, actual: Any, detail: str = "") -> None:
        self.add(section, name, expected, actual, status="WARN", detail=detail)

    def failures(self) -> list[Check]:
        return [check for check in self.checks if check.status == "FAIL"]

    def warnings(self) -> list[Check]:
        return [check for check in self.checks if check.status == "WARN"]


def rel_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT_DIR).as_posix()
    except ValueError:
        return path.as_posix()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def read_placeholder_ids(path: Path) -> set[str]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return {
            row["question_id"]
            for row in csv.DictReader(handle)
            if (row.get("is_placeholder") or "").strip().lower() == "true"
        }


def first_nonempty(record: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = record.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def option_labels(record: dict[str, Any]) -> list[str]:
    options = record.get("options")
    if not isinstance(options, list):
        return []
    return [
        str(option.get("label") or "")
        for option in options
        if isinstance(option, dict)
    ]


def is_placeholder_record(record: dict[str, Any], placeholder_ids: set[str]) -> bool:
    question_id = str(record.get("question_id") or record.get("id") or "")
    return (
        record.get("is_placeholder") is True
        or record.get("source_type") == "kg_rag_deterministic_fallback"
        or question_id in placeholder_ids
    )


def check_files(report: Report) -> None:
    section = "P0 文件与契约路径"
    report.add(section, "冻结题库文件存在", True, DEFAULT_BANK.is_file(), detail=rel_path(DEFAULT_BANK))
    report.add(
        section,
        "占位题清单存在",
        True,
        DEFAULT_PLACEHOLDER_CSV.is_file(),
        detail=rel_path(DEFAULT_PLACEHOLDER_CSV),
    )
    report.add(section, "MVP 60 题文件存在", True, DEFAULT_SUBSET.is_file(), detail=rel_path(DEFAULT_SUBSET))

    contract = next((path for path in CONTRACT_CANDIDATES if path.is_file()), None)
    if contract is None:
        report.add(section, "接口契约文件存在", True, False, detail="docs 与 mvp/ 均未找到")
    elif contract == CONTRACT_CANDIDATES[0]:
        report.add(section, "接口契约文件存在", True, True, detail=rel_path(contract))
    else:
        report.warn(
            section,
            "接口契约文件路径",
            rel_path(CONTRACT_CANDIDATES[0]),
            rel_path(contract),
            detail="契约目前只在本地 mvp/ 交接目录，docs 集成路径缺失；需 HJY 发布到集成分支",
        )

    baseline = next(
        (path for path in BASELINE_DECISION_CANDIDATES if path.is_file()), None
    )
    if baseline is None:
        report.add(section, "P0 基准确认文档存在", True, False, detail="docs 与 mvp/ 均未找到")
    elif baseline == BASELINE_DECISION_CANDIDATES[0]:
        report.add(section, "P0 基准确认文档存在", True, True, detail=rel_path(baseline))
    else:
        report.warn(
            section,
            "P0 基准确认文档路径",
            rel_path(BASELINE_DECISION_CANDIDATES[0]),
            rel_path(baseline),
            detail="文档目前只在本地 mvp/ 交接目录，docs 集成路径缺失；需 HJY 发布到集成分支",
        )


def check_bank(report: Report, bank: list[dict[str, Any]], placeholder_ids: set[str]) -> tuple[list[dict[str, Any]], set[str]]:
    section = "P0 题库口径"
    total = len(bank)
    placeholder_rows = [row for row in bank if is_placeholder_record(row, placeholder_ids)]
    usable_rows = [row for row in bank if not is_placeholder_record(row, placeholder_ids)]
    source_counter = Counter(str(row.get("source_type") or "") for row in usable_rows)
    usable_ids = {
        str(row.get("question_id") or row.get("id") or "") for row in usable_rows
    }

    report.add(section, "总题量", EXPECTED_TOTAL, total)
    report.add(section, "占位题数量", EXPECTED_PLACEHOLDER, len(placeholder_rows))
    report.add(section, "可用题数量", EXPECTED_USABLE, len(usable_rows))
    report.add(
        section,
        "可用题来源构成",
        EXPECTED_SOURCE,
        dict(sorted(source_counter.items())),
    )
    report.add(
        section,
        "占位题来源构成",
        {"kg_rag_deterministic_fallback": EXPECTED_FALLBACK},
        dict(
            sorted(
                Counter(
                    str(row.get("source_type") or "") for row in placeholder_rows
                ).items()
            )
        ),
    )
    report.add(section, "可用题 question_id 唯一", EXPECTED_USABLE, len(usable_ids))

    report.add(
        section,
        "可用题 validation_status=passed",
        len(usable_rows),
        sum(1 for row in usable_rows if row.get("validation_status") == "passed"),
    )
    report.add(
        section,
        "可用题选项数为 4",
        len(usable_rows),
        sum(1 for row in usable_rows if len(option_labels(row)) == 4),
    )
    report.add(
        section,
        "可用题答案为 A/B/C/D",
        len(usable_rows),
        sum(1 for row in usable_rows if str(row.get("answer") or "") in "ABCD"),
    )

    required_fields = {
        "question_id": ("question_id", "id"),
        "题干": ("stem_text", "stem"),
        "解析": ("explanation_text", "analysis"),
        "primary_kp_id": ("primary_kp_id",),
        "primary_kp_name": ("primary_kp_name",),
        "difficulty_level": ("difficulty_level",),
        "bloom_level": ("bloom_level",),
    }
    for label, keys in required_fields.items():
        filled = sum(1 for row in usable_rows if first_nonempty(row, *keys))
        report.add(section, f"可用题 {label} 非空", len(usable_rows), filled)

    alias_stem = sum(
        1
        for row in usable_rows
        if not first_nonempty(row, "stem_text") and first_nonempty(row, "stem")
    )
    alias_explanation = sum(
        1
        for row in usable_rows
        if not first_nonempty(row, "explanation_text")
        and first_nonempty(row, "analysis")
    )
    report.notes.append(
        f"可用题中 {alias_stem} 道仅提供 stem 别名、{alias_explanation} 道仅提供 analysis 别名；"
        "运行时会归一化为 stem_text/explanation_text。"
    )
    return usable_rows, usable_ids


def check_subset(
    report: Report,
    subset: list[dict[str, Any]],
    usable_ids: set[str],
    placeholder_ids: set[str],
) -> None:
    section = "P1 MVP 60 题契约"
    report.add(section, "MVP 题量", EXPECTED_SUBSET_TOTAL, len(subset))
    report.add(
        section,
        "MVP question_id 唯一",
        EXPECTED_SUBSET_TOTAL,
        len({str(row.get("question_id") or "") for row in subset}),
    )
    report.add(
        section,
        "MVP 学科分布",
        EXPECTED_SUBJECTS,
        dict(sorted(Counter(str(row.get("subject") or "") for row in subset).items())),
    )
    report.add(
        section,
        "MVP 难度分布",
        EXPECTED_DIFFICULTY,
        dict(
            sorted(
                Counter(str(row.get("difficulty_level") or "") for row in subset).items()
            )
        ),
    )
    report.add(
        section,
        "MVP Bloom 分布",
        EXPECTED_BLOOM,
        dict(
            sorted(
                Counter(str(row.get("bloom_level") or "") for row in subset).items()
            )
        ),
    )
    report.add(
        section,
        "MVP 来源分布",
        EXPECTED_SUBSET_SOURCE,
        dict(sorted(Counter(str(row.get("source_type") or "") for row in subset).items())),
    )
    report.add(
        section,
        "MVP 占位题数量",
        0,
        sum(1 for row in subset if row.get("is_placeholder") is True),
    )
    report.add(
        section,
        "MVP validation_status=passed",
        EXPECTED_SUBSET_TOTAL,
        sum(1 for row in subset if row.get("validation_status") == "passed"),
    )
    report.add(
        section,
        "MVP source_type 仅 seed/kg_rag_generated",
        EXPECTED_SUBSET_TOTAL,
        sum(
            1
            for row in subset
            if row.get("source_type") in {"seed", "kg_rag_generated"}
        ),
    )
    report.add(
        section,
        "MVP options 为四元素数组",
        EXPECTED_SUBSET_TOTAL,
        sum(1 for row in subset if len(option_labels(row)) == 4),
    )
    report.add(
        section,
        "MVP 答案为 A/B/C/D",
        EXPECTED_SUBSET_TOTAL,
        sum(1 for row in subset if str(row.get("answer") or "") in "ABCD"),
    )
    report.add(
        section,
        "MVP id == question_id",
        EXPECTED_SUBSET_TOTAL,
        sum(1 for row in subset if str(row.get("id") or "") == str(row.get("question_id") or "")),
    )
    report.add(
        section,
        "MVP stem_text == stem",
        EXPECTED_SUBSET_TOTAL,
        sum(1 for row in subset if str(row.get("stem_text") or "") == str(row.get("stem") or "")),
    )
    report.add(
        section,
        "MVP explanation_text == analysis",
        EXPECTED_SUBSET_TOTAL,
        sum(
            1
            for row in subset
            if str(row.get("explanation_text") or "") == str(row.get("analysis") or "")
        ),
    )

    required_fields = (
        "stem_text",
        "explanation_text",
        "primary_kp_id",
        "primary_kp_name",
        "difficulty_level",
        "bloom_level",
    )
    for label in required_fields:
        report.add(
            section,
            f"MVP {label} 非空",
            EXPECTED_SUBSET_TOTAL,
            sum(1 for row in subset if str(row.get(label) or "").strip()),
        )

    subset_ids = {str(row.get("question_id") or "") for row in subset}
    report.add(
        section,
        "MVP 题目全部来自可用题库",
        EXPECTED_SUBSET_TOTAL,
        len(subset_ids & usable_ids),
    )
    report.add(
        section,
        "MVP 题目均不在占位清单",
        0,
        len(subset_ids & placeholder_ids),
    )


def check_runtime(report: Report) -> None:
    section = "运行时过滤行为"
    try:
        from app.question_bank import FrozenQuestionBank
    except Exception as exc:  # pragma: no cover - defensive for standalone use
        report.add(section, "QuestionBank 可导入", True, False, detail=repr(exc))
        return

    bank = FrozenQuestionBank()
    _, default_total, _ = bank.list_questions(
        page=1, page_size=1, include_fallback=False
    )
    _, mvp_total, _ = bank.list_questions(
        page=1, page_size=1, mvp_only=True, include_fallback=False
    )
    _, placeholder_total, _ = bank.list_questions(
        page=1, page_size=1, is_placeholder=True, include_fallback=False
    )
    mvp_items, _, _ = bank.list_questions(
        page=1, page_size=EXPECTED_SUBSET_TOTAL, mvp_only=True, include_fallback=False
    )
    mvp_item_ids = {item.question_id for item in mvp_items}
    placeholder_ids = set(bank.placeholder_ids)

    report.add(section, "默认列表可用题数", EXPECTED_USABLE, default_total)
    report.add(section, "mvp_only=true 题数", EXPECTED_SUBSET_TOTAL, mvp_total)
    report.add(section, "显式占位题审计数", EXPECTED_PLACEHOLDER, placeholder_total)
    report.add(
        section,
        "mvp_only 结果不含占位题",
        0,
        len(mvp_item_ids & placeholder_ids),
    )
    report.add(
        section,
        "mvp_only 结果不含回退题",
        0,
        len(
            {
                item.question_id
                for item in mvp_items
                if bank.by_id[item.question_id].get("source_type")
                == "kg_rag_deterministic_fallback"
            }
        ),
    )

    facets = bank.facets(mvp_only=True)
    report.add(
        section,
        "facets(mvp_only) 学科分布",
        EXPECTED_SUBJECTS,
        dict(sorted(facets.subjects.items())),
    )
    report.add(
        section,
        "facets(mvp_only) 难度分布",
        EXPECTED_DIFFICULTY,
        dict(sorted(facets.difficulty_levels.items())),
    )
    report.add(
        section,
        "facets(mvp_only) Bloom 分布",
        EXPECTED_BLOOM,
        dict(sorted(facets.bloom_levels.items())),
    )


def current_branch() -> str:
    head = ROOT_DIR / ".git" / "HEAD"
    try:
        text = head.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    prefix = "ref: refs/heads/"
    return text[len(prefix) :] if text.startswith(prefix) else ""


def check_branch_alignment(report: Report) -> None:
    section = "集成分支对齐"
    branch = current_branch()
    expected = (
        branch
        if branch in {"feature/dyh-mvp-wednesday", "feature/mvp-wednesday"}
        else "feature/dyh-mvp-wednesday"
    )
    if branch in {expected, "feature/mvp-wednesday"}:
        report.add(section, "当前开发分支", expected, branch)
    else:
        report.warn(
            section,
            "当前开发分支",
            expected,
            branch or "unknown",
            detail="Week5 产出应提交到 feature/dyh-mvp-wednesday",
        )
    report.notes.append(
        "统一集成分支为 feature/mvp-wednesday；DyH 个人分支为 feature/dyh-mvp-wednesday。"
    )
    report.notes.append(
        "本地 AI-Sample2Exam-feature-mvp-wednesday 仅为只读参考快照，未修改、未提交。"
    )


def render_markdown(report: Report, args: argparse.Namespace) -> str:
    failures = report.failures()
    warnings = report.warnings()
    lines = [
        "# MVP P0 基准校验报告 v1",
        "",
        "生成方式：`venv/Scripts/python.exe scripts/check_mvp_baseline.py`",
        "",
        "## 1. 结论",
        "",
        f"- 检查项：{len(report.checks)}",
        f"- 通过：{len(report.checks) - len(failures) - len(warnings)}",
        f"- 警告：{len(warnings)}",
        f"- 失败：{len(failures)}",
        f"- 总判定：{'PASS' if not failures else 'FAIL'}",
        "",
        "## 2. 输入文件",
        "",
        f"- 冻结题库：`{rel_path(args.bank)}`",
        f"- 占位题清单：`{rel_path(args.placeholder_csv)}`",
        f"- MVP 60 题：`{rel_path(args.subset)}`",
        "",
        "## 3. 检查明细",
        "",
        "| 分区 | 检查项 | 期望 | 实际 | 结果 | 说明 |",
        "|---|---|---|---|---|---|",
    ]
    for check in report.checks:
        lines.append(
            "| {section} | {name} | `{expected}` | `{actual}` | {status} | {detail} |".format(
                section=check.section,
                name=check.name,
                expected=json.dumps(check.expected, ensure_ascii=False),
                actual=json.dumps(check.actual, ensure_ascii=False),
                status=check.status,
                detail=check.detail.replace("|", "\\|"),
            )
        )
    lines.extend(["", "## 4. 说明", ""])
    if report.notes:
        lines.extend(f"- {note}" for note in report.notes)
    else:
        lines.append("- 无")
    lines.extend(["", "## 5. 待办", ""])
    if warnings:
        lines.extend(f"- [ ] {check.name}：{check.detail}" for check in warnings)
    else:
        lines.append("- 无")
    lines.append("")
    return "\n".join(lines)


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MVP P0 baseline checker")
    parser.add_argument("--bank", type=Path, default=DEFAULT_BANK)
    parser.add_argument(
        "--placeholder-csv", type=Path, default=DEFAULT_PLACEHOLDER_CSV
    )
    parser.add_argument("--subset", type=Path, default=DEFAULT_SUBSET)
    parser.add_argument(
        "--json-out",
        type=Path,
        default=ROOT_DIR / "reports" / "week4_mvp" / "p0_baseline_check_v1.json",
    )
    parser.add_argument(
        "--md-out",
        type=Path,
        default=ROOT_DIR / "reports" / "week4_mvp" / "p0_baseline_check_v1.md",
    )
    parser.add_argument(
        "--skip-runtime",
        action="store_true",
        help="Skip QuestionBank import and filter checks",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    report = Report()
    check_files(report)

    if not args.bank.is_file():
        report.add("P0 题库口径", "冻结题库可读取", True, False, detail=str(args.bank))
        bank: list[dict[str, Any]] = []
    else:
        bank = read_jsonl(args.bank)

    if not args.placeholder_csv.is_file():
        report.add(
            "P0 题库口径",
            "占位题清单可读取",
            True,
            False,
            detail=str(args.placeholder_csv),
        )
        placeholder_ids: set[str] = set()
    else:
        placeholder_ids = read_placeholder_ids(args.placeholder_csv)

    usable_rows, usable_ids = check_bank(report, bank, placeholder_ids)

    if args.subset.is_file():
        subset = read_jsonl(args.subset)
    else:
        subset = []
        report.add("P1 MVP 60 题契约", "MVP 题集可读取", True, False, detail=str(args.subset))
    check_subset(report, subset, usable_ids, placeholder_ids)

    if not args.skip_runtime:
        check_runtime(report)
    check_branch_alignment(report)

    failures = report.failures()
    warnings = report.warnings()

    print("MVP P0 baseline check")
    print(f"  checks : {len(report.checks)}")
    print(f"  pass   : {len(report.checks) - len(failures) - len(warnings)}")
    print(f"  warn   : {len(warnings)}")
    print(f"  fail   : {len(failures)}")
    for check in failures:
        print(f"  FAIL   : [{check.section}] {check.name}: {check.actual!r} != {check.expected!r}")
    for check in warnings:
        print(f"  WARN   : [{check.section}] {check.name}: {check.actual!r} ({check.detail})")

    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(
        json.dumps(
            {
                "passed": not failures,
                "checks": [
                    {
                        "section": check.section,
                        "name": check.name,
                        "status": check.status,
                        "expected": check.expected,
                        "actual": check.actual,
                        "detail": check.detail,
                    }
                    for check in report.checks
                ],
                "notes": report.notes,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    args.md_out.parent.mkdir(parents=True, exist_ok=True)
    args.md_out.write_text(render_markdown(report, args), encoding="utf-8")

    print(f"  json   : {args.json_out}")
    print(f"  md     : {args.md_out}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
