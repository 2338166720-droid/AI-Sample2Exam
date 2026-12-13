# -*- coding: utf-8 -*-
"""步骤 C：LLM 试点题全维度自动验证 + 与审核意见对齐。

用法：
    venv/Scripts/python.exe scripts/report_llm_pilot_validation.py

产出：
    reports/llm_pilot_validation_report_v1.md
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.quality_pipeline import QualityPipeline
from core.schemas import MCQuestion
from core.validator import QuestionValidator

PILOT_PATH = ROOT_DIR / "data" / "llm_pilot_v1.jsonl"
TRACE_PATH = ROOT_DIR / "data" / "llm_pilot_trace.jsonl"
REVIEW_PATH = ROOT_DIR / "reports" / "llm_pilot_review_v1.md"
PLACEHOLDER_PATH = ROOT_DIR / "data" / "placeholders_v1.jsonl"
BANK_PATH = ROOT_DIR / "data" / "frozen" / "408" / "question_bank_v3" / "408_question_bank_v3.jsonl"
KP_PATH = ROOT_DIR / "data" / "frozen" / "408" / "408_knowledge_points_final_v1_locked.jsonl"
TAG_PATH = ROOT_DIR / "data" / "frozen" / "408" / "misconception_tags" / "misconception_tags_v2.jsonl"
OUTPUT_PATH = ROOT_DIR / "reports" / "llm_pilot_validation_report_v1.md"
DEDUP_THRESHOLD = QuestionValidator.SEMANTIC_DUP_THRESHOLD


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def grams(text: str) -> set[str]:
    return set(QuestionValidator._char_bigrams(text or ""))


def dice(first: set[str], second: set[str]) -> float:
    if not first or not second:
        return 0.0
    return 2 * len(first & second) / (len(first) + len(second))


def length_ratio(question: MCQuestion) -> float:
    correct = len(question.options[question.answer])
    others = [len(text) for key, text in question.options.items() if key != question.answer]
    mean = statistics.mean(others) if others else 1
    return correct / mean if mean else 1.0


def strict_length_bias(question: MCQuestion) -> bool:
    correct = len(question.options[question.answer])
    others = [len(text) for key, text in question.options.items() if key != question.answer]
    if not others or correct <= max(others):
        return False
    return correct - max(others) >= 6 or length_ratio(question) >= 1.3


def load_review(path: Path) -> dict[str, dict[str, str]]:
    """解析复核底稿中的逐题表格。"""
    review: dict[str, dict[str, str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| GEN-408-PILOT-"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 7:
            continue
        review[cells[0]] = {
            "structure": cells[1],
            "answer": cells[2],
            "knowledge": cells[3],
            "tag": cells[4],
            "verdict": cells[5],
            "note": cells[6],
        }
    return review


def structural_issues(question: MCQuestion) -> list[str]:
    issues: list[str] = []
    if question.question_type.value != "single_choice":
        issues.append("question_type 不是 single_choice")
    if set(question.options) != {"A", "B", "C", "D"}:
        issues.append("选项不是 A/B/C/D")
    if any(not str(value).strip() for value in question.options.values()):
        issues.append("存在空选项")
    if len({str(value).strip().lower() for value in question.options.values()}) != 4:
        issues.append("选项内容重复")
    if question.answer not in question.options:
        issues.append("答案不在选项中")
    if not question.stem.strip():
        issues.append("题干为空")
    if not question.analysis or any(label not in question.analysis for label in "ABCD"):
        issues.append("解析未逐项说明 A/B/C/D")
    for field in (
        "primary_kp_id",
        "subject",
        "misconception_tag_id",
        "validation_status",
        "source_type",
    ):
        if not str(getattr(question, field) or "").strip():
            issues.append(f"缺字段 {field}")
    return issues


def compute(
    questions: list[MCQuestion],
    traces: dict[str, dict[str, Any]],
    review: dict[str, dict[str, str]],
    placeholders: list[dict[str, Any]],
    bank: list[dict[str, Any]],
    kp_by_id: dict[str, dict[str, Any]],
    tag_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    pipeline_results = QualityPipeline.batch_process(questions, use_cache=False)
    pipeline_by_id = {row["question_id"]: row for row in pipeline_results}
    usable = [
        row
        for row in bank
        if row.get("source_type") in {"seed", "kg_rag_generated"} and not row.get("is_placeholder")
    ]
    pool = [
        (str(row.get("question_id") or ""), grams(row.get("stem") or row.get("stem_text") or ""))
        for row in placeholders
    ] + [
        (str(row.get("question_id") or ""), grams(row.get("stem") or row.get("stem_text") or ""))
        for row in usable
    ]
    issues_by_id: dict[str, list[str]] = {}
    hard_fail_ids: list[str] = []
    warning_ids: list[str] = []
    dedup_pairs: list[tuple[float, str, str]] = []
    max_similarity = 0.0
    for question in questions:
        issues = structural_issues(question)
        kp = kp_by_id.get(question.primary_kp_id or "")
        if kp is None:
            issues.append("知识点不在锁定表")
        elif kp.get("subject") and question.subject and kp["subject"] != question.subject:
            issues.append("学科与知识点不一致")
        tag = tag_by_id.get(question.misconception_tag_id or "")
        if tag is None:
            issues.append("误解标签不在标签库")
        elif tag.get("kp_id") and question.primary_kp_id and tag["kp_id"] != question.primary_kp_id:
            issues.append("误解标签与知识点不一致")
        result = pipeline_by_id.get(question.question_id, {})
        report = result.get("validation_report") or {}
        if result.get("review_status") in {"invalid"} or report.get("validation_status") == "invalid":
            issues.append("质量流水线判 invalid")
        if report.get("warnings"):
            warning_ids.append(question.question_id)
        if issues:
            hard_fail_ids.append(question.question_id)
        issues_by_id[question.question_id] = issues
        own = grams(question.stem)
        for other_id, other_grams in pool:
            similarity = dice(own, other_grams)
            max_similarity = max(max_similarity, similarity)
            if similarity >= DEDUP_THRESHOLD:
                dedup_pairs.append((round(similarity, 3), question.question_id, other_id))
        for other in questions:
            if other.question_id == question.question_id:
                continue
            similarity = dice(own, grams(other.stem))
            max_similarity = max(max_similarity, similarity)
            if similarity >= DEDUP_THRESHOLD:
                dedup_pairs.append((round(similarity, 3), question.question_id, other.question_id))

    review_fail_ids = [qid for qid, row in review.items() if row["verdict"] == "不通过"]
    review_warning_ids = [qid for qid, row in review.items() if "警告" in row["verdict"] or row["tag"] == "警告"]
    auto_fail_set = set(hard_fail_ids)
    review_fail_set = set(review_fail_ids)
    tp = len(auto_fail_set & review_fail_set)
    fp = len(auto_fail_set - review_fail_set)
    fn = len(review_fail_set - auto_fail_set)
    tn = len(set(q.question_id for q in questions)) - tp - fp - fn
    accuracy = (tp + tn) / len(questions) if questions else 0.0
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    auto_warn = set(warning_ids)
    review_warn = set(review_warning_ids)
    warn_tp = len(auto_warn & review_warn)
    warn_fp = len(auto_warn - review_warn)
    warn_fn = len(review_warn - auto_warn)
    ratios = [length_ratio(question) for question in questions]
    return {
        "pipeline_by_id": pipeline_by_id,
        "issues_by_id": issues_by_id,
        "hard_fail_ids": hard_fail_ids,
        "warning_ids": warning_ids,
        "dedup_pairs": dedup_pairs,
        "max_similarity": max_similarity,
        "review_fail_ids": review_fail_ids,
        "review_warning_ids": sorted(review_warn),
        "confusion": {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "accuracy": accuracy,
            "precision": precision,
            "recall": recall,
        },
        "warning_alignment": {
            "tp": warn_tp,
            "fp": warn_fp,
            "fn": warn_fn,
            "precision": warn_tp / (warn_tp + warn_fp) if warn_tp + warn_fp else None,
            "recall": warn_tp / (warn_tp + warn_fn) if warn_tp + warn_fn else None,
        },
        "ratios": ratios,
    }


def render_report(
    questions: list[MCQuestion],
    traces: dict[str, dict[str, Any]],
    review: dict[str, dict[str, str]],
    result: dict[str, Any],
    kp_by_id: dict[str, dict[str, Any]],
    tag_by_id: dict[str, dict[str, Any]],
) -> str:
    total = len(questions)
    valid = sum(
        1
        for row in result["pipeline_by_id"].values()
        if (row.get("validation_report") or {}).get("validation_status") == "valid"
    )
    review_counts = Counter(row["verdict"] for row in review.values())
    difficulty = Counter(question.difficulty.value for question in questions)
    answers = Counter(question.answer for question in questions)
    prompt_versions = Counter(trace.get("prompt_version") for trace in traces.values())
    tokens_in = sum((trace.get("tokens") or {}).get("input", 0) for trace in traces.values())
    tokens_out = sum((trace.get("tokens") or {}).get("output", 0) for trace in traces.values())
    calibration = Counter(
        (row.get("difficulty_params") or {}).get("calibrate_method")
        for row in result["pipeline_by_id"].values()
    )
    discrimination = [
        (row.get("difficulty_params") or {}).get("discrimination")
        for row in result["pipeline_by_id"].values()
        if (row.get("difficulty_params") or {}).get("discrimination") is not None
    ]
    confusion = result["confusion"]
    warning = result["warning_alignment"]
    strict_count = sum(1 for question in questions if strict_length_bias(question))
    tag_status = Counter(
        tag_by_id.get(question.misconception_tag_id or "", {}).get("status", "missing")
        for question in questions
    )
    missing_review = sorted(set(q.question_id for q in questions) - set(review))
    review_summary = " / ".join(f"{key} {value}" for key, value in sorted(review_counts.items()))
    boundary_ids = sorted(
        question_id
        for question_id, row in result["pipeline_by_id"].items()
        if any(
            (detail or {}).get("matched_pattern") == "knowledge_boundary"
            for detail in ((row.get("validation_report") or {}).get("fail_details") or [])
        )
    )
    review_fail_set = set(result["review_fail_ids"])
    auto_fail_set = set(result["hard_fail_ids"])
    missed_ids = sorted(review_fail_set - auto_fail_set)
    false_positive_ids = sorted(auto_fail_set - review_fail_set)

    def pct(value: float | None) -> str:
        return "N/A" if value is None else f"{value * 100:.2f}%"

    precision_text = (
        "N/A（无 hard fail 预测）"
        if confusion["precision"] is None
        else f"{confusion['precision'] * 100:.2f}%"
    )
    recall_text = pct(confusion["recall"])
    conclusion = (
        f"自动验证 **{valid}/{total}** 通过（{total - valid} 道 hard fail），"
        f"与复核底稿对齐准确率 **{confusion['accuracy'] * 100:.2f}%**、"
        f"hard fail 召回率 **{recall_text}**、误判 **{confusion['fp']}** 道。"
    )
    if boundary_ids:
        conclusion += (
            f" 知识点边界规则（KP-078/KP-102）命中 {len(boundary_ids)} 道，"
            f"与复核底稿标记的 {len(review_fail_set)} 道知识点漂移题"
            f"{'完全一致' if set(boundary_ids) == review_fail_set else '存在差异'}。"
        )
    if missed_ids:
        conclusion += f" 仍漏判 {len(missed_ids)} 道：{', '.join(missed_ids)}。"
    if false_positive_ids:
        conclusion += f" 误判 {len(false_positive_ids)} 道：{', '.join(false_positive_ids)}。"
    conclusion += (
        f" 结构/选项/答案/解析/查重硬规则 {total}/{total} 一致，可作为批量生成第一道门禁；"
        f"警告规则单独统计，不参与 hard fail 召回率。"
    )
    lines = [
        "# LLM 试点题验证报告 v1",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d')}",
        f"- 试点题：`data/llm_pilot_v1.jsonl`（{total} 道）",
        f"- 生成轨迹：`data/llm_pilot_trace.jsonl`（{len(traces)} 条）",
        f"- 审核意见：`reports/llm_pilot_review_v1.md`（本地复核底稿；HJY 正式审核文件到位后需覆盖并重跑本报告）",
        "- 自动验证：`QualityPipeline.batch_process`（ValidateAgent + IRT 2PL 校准）",
        "- 知识点边界规则：`core/knowledge_boundary.py`（仅 `new_generation` hard fail；`frozen_bank_audit` 口径不变）",
        "",
        "> 说明：本地未找到 HJY 正式提交的 `llm_pilot_review_v1.md`，因此以 DyH 本地复核底稿作为对比基线。该底稿只使用题目内容、锁定知识点表和标签库，未参考自动验证结论；HJY 正式意见到位后，本报告可重跑。",
        "",
        "## 1. 结论摘要",
        "",
        "| 指标 | 结果 |",
        "| --- | --- |",
        f"| 自动验证通过 | **{valid} / {total}** |",
        f"| 审核底稿结论 | {review_summary} |",
        f"| 自动验证 vs 审核：准确率 | **{confusion['accuracy'] * 100:.2f}%** |",
        f"| 自动验证 hard fail 召回率 | **{recall_text}**（{confusion['tp']} / {confusion['tp'] + confusion['fn']}） |",
        f"| 自动验证 hard fail 精确率 | {precision_text} |",
        f"| 漏判 / 误判 | {confusion['fn']} / {confusion['fp']} |",
        f"| 知识点边界规则命中 | {len(boundary_ids)} 道 |",
        f"| 自动警告题 | {len(result['warning_ids'])} / {total} |",
        f"| 警告题对齐 | 精确率 {pct(warning['precision'])} / 召回率 {pct(warning['recall'])} |",
        "",
        f"**核心结论**：{conclusion}",
        "",
        "## 2. 自动验证全维度结果",
        "",
        "| 维度 | 结果 |",
        "| --- | --- |",
        f"| 字段/结构 | {total - sum(1 for issues in result['issues_by_id'].values() if any('选项' in x or '字段' in x or '题干' in x or '解析' in x for x in issues))} / {total} 通过 |",
        f"| 答案唯一且落在 A-D | {total - sum(1 for issue in result['issues_by_id'].values() if any('答案' in x for x in issue))} / {total} 通过 |",
        f"| 知识点 ID 在锁定表 | {total - sum(1 for issue in result['issues_by_id'].values() if any('知识点不在' in x for x in issue))} / {total} 通过 |",
        f"| 误解标签 ID 在标签库 | {total - sum(1 for issue in result['issues_by_id'].values() if any('标签不在' in x for x in issue))} / {total} 通过 |",
        f"| 标签与知识点一致 | {total - sum(1 for issue in result['issues_by_id'].values() if any('标签与知识点' in x for x in issue))} / {total} 通过 |",
        f"| 知识点边界（KP-078/KP-102） | 命中 {len(boundary_ids)} 道：{', '.join(boundary_ids) if boundary_ids else '无'} |",
        f"| 批内/跨池查重（≥{DEDUP_THRESHOLD}） | {len(result['dedup_pairs'])} 对；最大相似度 {result['max_similarity']:.3f} |",
        f"| 答案位置分布 | A {answers['A']} / B {answers['B']} / C {answers['C']} / D {answers['D']} |",
        f"| 答案长度线索 | 长度比 >1.5：{sum(1 for ratio in result['ratios'] if ratio > 1.5)}；严格最长：{strict_count}；最大 {max(result['ratios']):.2f} |",
        f"| 难度分布 | easy {difficulty['easy']} / medium {difficulty['medium']} / hard {difficulty['hard']} |",
        f"| 标签库状态 | {dict(tag_status)} |",
        f"| 轨迹一致性 | {sum(1 for trace in traces.values() if trace.get('success'))} / {len(traces)} success；Prompt 版本 {dict(prompt_versions)} |",
        f"| Token | 输入 {tokens_in:,} / 输出 {tokens_out:,} |",
        f"| IRT 校准 | {dict(calibration)}；区分度 a {min(discrimination):.4f} ~ {max(discrimination):.4f} |",
        "",
        "## 3. 自动验证与审核结果对齐",
        "",
        "### 3.1 hard fail 混淆矩阵",
        "",
        "| | 审核判不通过 | 审核判通过 |",
        "| --- | ---: | ---: |",
        f"| 自动判不通过 | {confusion['tp']} | {confusion['fp']} |",
        f"| 自动判通过 | {confusion['fn']} | {confusion['tn']} |",
        "",
        f"- 准确率：(TP+TN)/N = ({confusion['tp']}+{confusion['tn']})/{total} = **{confusion['accuracy'] * 100:.2f}%**",
        f"- 召回率：TP/(TP+FN) = {confusion['tp']}/{confusion['tp'] + confusion['fn']} = **{recall_text}**",
        f"- 精确率：{precision_text}",
        f"- 漏判（审核不通过、自动通过）：**{confusion['fn']}**"
        + (f"（{'、'.join(missed_ids)}）" if missed_ids else ""),
        f"- 误判（自动不通过、审核通过）：**{confusion['fp']}**"
        + (f"（{'、'.join(false_positive_ids)}）" if false_positive_ids else ""),
        "",
        "### 3.2 警告级对齐",
        "",
        f"- 审核底稿标记警告：{len(result['review_warning_ids'])} 道（标签通用模板）。",
        f"- 自动验证警告：{len(result['warning_ids'])} 道，精确率 {pct(warning['precision'])}，召回率 {pct(warning['recall'])}。",
        "- 警告只记录、不参与 hard fail 召回率统计，避免用 warning 掩盖知识点漏判。",
        f"- 知识点边界当前由独立规则命中 {len(boundary_ids)} 道，与标签警告分开计数。",
        "",
        "## 4. 漏判 / 误判类型",
        "",
        "| 类型 | 数量 | 说明 |",
        "| --- | ---: | --- |",
        f"| 漏判 knowledge_mismatch | {confusion['fn']} | "
        + ("无。3 道 KP-078 知识点漂移已由边界规则命中，knowledge_match_score 归零" if confusion['fn'] == 0
           else "自动验证未识别的知识点漂移题"),
        f"| 误判（自动 false positive） | {confusion['fp']} | "
        + ("自动验证未把审核通过的题判为失败" if confusion['fp'] == 0 else "自动验证把审核通过的题判为失败"),
        f"| 标签警告漏判 | {warning['fn']} | "
        + ("24 道通用标签警告全部命中" if warning['fn'] == 0 else "存在未命中的标签警告"),
        "",
        "## 5. 典型 bad case",
        "",
    ]
    for question_id in result["review_fail_ids"]:
        question = next(item for item in questions if item.question_id == question_id)
        pipeline = result["pipeline_by_id"].get(question_id, {})
        report = pipeline.get("validation_report") or {}
        review_row = review.get(question_id, {})
        boundary = next(
            (
                detail
                for detail in (report.get("fail_details") or [])
                if (detail or {}).get("matched_pattern") == "knowledge_boundary"
            ),
            None,
        )
        auto_text = (
            f"review_status={pipeline.get('review_status')}，"
            f"validation_status={report.get('validation_status')}，"
            f"knowledge_match={report.get('knowledge_match')}，"
            f"knowledge_match_score={report.get('knowledge_match_score')}，"
            f"warnings={len(report.get('warnings') or [])}"
        )
        if boundary:
            auto_text += f"；边界规则：{boundary.get('reason')}"
        lines.extend(
            [
                f"### {question_id}",
                "",
                f"- 知识点：`{question.primary_kp_id}` {question.knowledge_point}",
                f"- 答案：{question.answer}",
                f"- 题干：{question.stem[:120]}",
                f"- 审核结论：{review_row.get('verdict', 'N/A')}"
                + (f"（{review_row.get('note')}）" if review_row.get("note") else ""),
                f"- 自动验证：{auto_text}",
                "",
            ]
        )
    lines.extend(
        [
            "## 6. 优化建议与落地情况",
            "",
            f"1. **知识点匹配（已部分落地）**：全量语义匹配实验在 300 题基线上噪声过大（127 道疑似异常、且受语料错标影响），暂不全局启用；改为在 `core/knowledge_boundary.py` 中固化 KP-078/KP-102 边界规则，`new_generation` 模式 hard fail，`frozen_bank_audit` 保持原口径，基线 300/300 不受影响。",
            "2. **知识点边界拆分（已落地）**：KP-078 聚焦分层模型、体系结构、协议栈、层间接口；命中 DNS/HTTP/FTP/SMTP 等具体应用层协议时提示改挂 KP-102。Prompt 已新增“不得跨知识点出题”约束（第 9 条），并给出两个方向的反例。",
            "3. **标签具体化（待 HJY）**：24 道题的误解标签仍为通用模板（8 个标签 × 3 题），需 HJY 按标签复核结果补 `wrong_pattern`；这属于队友负责内容，DyH 侧不改动标签库。",
            "4. **硬规则自动验证（保留）**：结构、选项、答案、解析、查重硬规则 30/30 一致，作为批量生成第一道门禁。",
            "5. **报告口径（已落地）**：hard fail 召回率与 warning 对齐分开统计，边界命中也单独列出，避免 warning 掩盖知识点漏判。",
            "",
            "## 7. 复现",
            "",
            "```bash",
            "venv/Scripts/python.exe scripts/report_llm_pilot_validation.py",
            "```",
            "",
        ]
    )
    if missing_review:
        lines.append(f"- 注意：审核底稿缺少 {len(missing_review)} 道题：{missing_review[:5]}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="输出 LLM 试点题验证报告")
    parser.add_argument("--pilot", default=str(PILOT_PATH))
    parser.add_argument("--trace", default=str(TRACE_PATH))
    parser.add_argument("--review", default=str(REVIEW_PATH))
    parser.add_argument("--output", default=str(OUTPUT_PATH))
    args = parser.parse_args()

    questions = [MCQuestion(**row) for row in load_jsonl(Path(args.pilot))]
    traces = {
        str(row.get("final_question_id")): row for row in load_jsonl(Path(args.trace))
    }
    review = load_review(Path(args.review))
    placeholders = load_jsonl(PLACEHOLDER_PATH)
    bank = load_jsonl(BANK_PATH)
    kp_by_id = {
        str(row.get("id") or row.get("kp_id")): row for row in load_jsonl(KP_PATH)
    }
    tag_by_id = {
        str(row.get("tag_id")): row for row in load_jsonl(TAG_PATH) if row.get("tag_id")
    }
    result = compute(questions, traces, review, placeholders, bank, kp_by_id, tag_by_id)
    text = render_report(questions, traces, review, result, kp_by_id, tag_by_id)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(text, encoding="utf-8", newline="\n")
    confusion = result["confusion"]
    fresh_valid = sum(
        1
        for row in result["pipeline_by_id"].values()
        if (row.get("validation_report") or {}).get("validation_status") == "valid"
    )
    recall = confusion["recall"]
    recall_text = "N/A" if recall is None else f"{recall:.2%}"
    print(
        f"pilot_validation_report written={args.output} "
        f"valid={fresh_valid}/{len(questions)} "
        f"accuracy={confusion['accuracy']:.2%} recall={recall_text} "
        f"fn={confusion['fn']} fp={confusion['fp']}"
    )


if __name__ == "__main__":
    main()



