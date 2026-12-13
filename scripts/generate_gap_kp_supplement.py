"""补充生成 5 个缺口知识点的占位题（独立于 116 道主批次，可选）。

背景：v3.3 基线的 116 道回退题模板不包含 KP-100 / 101 / 102 / 109 / 110，
因此这 116 道重生成题本批覆盖 105 / 110；但这 5 个知识点在 184 道可用题中
已有题目，按映射回填后全库仍为 110 / 110。本脚本为“希望占位题批次自身也
覆盖 110 / 110”的场景各生成 1 道补充题，单独落盘，供胡金燕决定是否纳入。

产出：
    data/placeholder_gap_kp_supplement_v1.jsonl   5 道补充题（is_placeholder=True）
    data/placeholder_gap_kp_trace.jsonl           生成轨迹
    reports/gap_kp_supplement_validation_report.md 验证 + 校准摘要

注意：
- 不修改 116 道主批次、不回填冻结基线；
- 补充题仍需胡金燕复核；
- 4 个知识点当前只绑定 draft 标签（MIS-NET-024..027），与基线已知问题一致。
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agent.question_agent import QuestionAgent
from core import quality_pipeline as pipeline_module
from core.quality_pipeline import QualityPipeline
from core.schemas import DifficultyLevel
from utils.logger import logger

KP_FILE = ROOT_DIR / "data" / "frozen" / "408" / "408_knowledge_points_final_v1_locked.jsonl"
TAG_FILE = ROOT_DIR / "data" / "frozen" / "408" / "misconception_tags" / "misconception_tags_v2.jsonl"
GAP_KPS = ["KP-100", "KP-101", "KP-102", "KP-109", "KP-110"]
OUTPUT = ROOT_DIR / "data" / "placeholder_gap_kp_supplement_v1.jsonl"
TRACE = ROOT_DIR / "data" / "placeholder_gap_kp_trace.jsonl"
REPORT = ROOT_DIR / "reports" / "gap_kp_supplement_validation_report.md"


def load_jsonl(path: Path) -> List[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]


def main() -> None:
    kp_rows = {
        str(row.get("id") or row.get("kp_id")): row for row in load_jsonl(KP_FILE)
    }
    tag_by_kp = {
        str(tag.get("kp_id")): tag
        for tag in load_jsonl(TAG_FILE)
        if tag.get("kp_id")
    }
    agent = QuestionAgent(workers=1)
    questions = []
    traces = []
    failures = []
    for position, kp_id in enumerate(GAP_KPS):
        kp = kp_rows.get(kp_id)
        if not kp:
            failures.append((kp_id, "知识点不在锁定表"))
            continue
        answer_target = "ABCD"[position % 4]
        question, trace = agent.generate_single(
            str(kp.get("name")),
            DifficultyLevel.MEDIUM,
            answer_target=answer_target,
            request_id=f"gap-supplement-{kp_id}",
        )
        question_id = f"GEN-408-SUP-{kp_id}-001"
        trace["final_question_id"] = question_id if question is not None else None
        trace["supplement_for"] = kp_id
        traces.append(trace)
        if question is None:
            failures.append((kp_id, trace.get("error")))
            continue
        question.question_id = question_id
        question.is_placeholder = True
        question.placeholder_reason = "gap_kp_supplement_pending_review"
        question.generation_status = "candidate"
        tag = tag_by_kp.get(kp_id) or {}
        question.misconception_tag = str(
            question.misconception_tag or tag.get("tag_name") or ""
        ) or None
        question.misconception_tag_id = str(
            question.misconception_tag_id or tag.get("tag_id") or ""
        ) or None
        questions.append(question)
        logger.info(
            f"[gap-supplement] {kp_id} {kp.get('name')} 生成成功："
            f"{question.validation_status}"
        )

    if not questions:
        raise SystemExit(f"补充题全部生成失败：{failures}")
    if failures:
        logger.warning(f"[gap-supplement] 失败 {len(failures)} 个：{failures}")

    pipeline_module._calibrate_agent.DEFAULT_TIMEOUT = 600
    pipeline_results = QualityPipeline.batch_process(questions, use_cache=False)
    for question, result in zip(questions, pipeline_results):
        trace = next(
            trace
            for trace in traces
            if trace.get("final_question_id") == question.question_id
        )
        trace["pipeline"] = {
            "review_status": result.get("review_status"),
            "confidence_level": result.get("confidence_level"),
            "combined_confidence": result.get("combined_confidence"),
            "difficulty_params": result.get("difficulty_params"),
            "validation_status": question.validation_status,
        }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8") as handle:
        for question in questions:
            handle.write(
                json.dumps(question.model_dump(mode="json"), ensure_ascii=False) + "\n"
            )
    with TRACE.open("w", encoding="utf-8") as handle:
        for trace in traces:
            handle.write(json.dumps(trace, ensure_ascii=False) + "\n")

    answers = Counter(question.answer for question in questions)
    review = Counter(
        (result.get("review_status") or "") for result in pipeline_results
    )
    valid = sum(1 for question in questions if question.validation_status == "valid")
    tag_status = Counter(
        (tag_by_kp.get(str(question.primary_kp_id)) or {}).get("status", "missing")
        for question in questions
    )
    lines = [
        "# 缺口知识点补充题验证报告",
        "",
        "- 生成时间：2026-12-13",
        f"- 目标知识点：{'、'.join(GAP_KPS)}",
        f"- 生成题数：{len(questions)} / {len(GAP_KPS)}",
        f"- 验证通过：{valid}",
        f"- 答案分布：{dict(answers)}",
        f"- 标签库状态：{dict(tag_status)}",
        f"- 审核状态：{dict(review)}",
        "",
        "## 题目清单",
        "",
        "| 知识点 | 题号 | 难度 | 答案 | 生成状态 | 审核状态 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for question, result in zip(questions, pipeline_results):
        lines.append(
            f"| {question.primary_kp_id} {question.knowledge_point} | "
            f"`{question.question_id}` | {question.difficulty.value} | "
            f"{question.answer} | {question.validation_status} | "
            f"{result.get('review_status')} |"
        )
    if failures:
        lines += ["", "## 失败知识点", ""]
        for kp_id, reason in failures:
            lines.append(f"- {kp_id}：{reason}")
    lines += [
        "",
        "## 说明",
        "",
        "1. 本批独立于 116 道主批次，不修改主批次文件，也不回填冻结基线。",
        "2. 补充题全部标记 `is_placeholder=true`，需胡金燕复核后再决定是否入库。",
        "3. KP-101 / 102 / 109 / 110 当前绑定的标签为 draft，与基线已知的 4 个 draft 标签一致。",
        "4. 184 道可用题中已有这 5 个知识点的题目，按映射回填后全库为 110 / 110；本批次仅用于让占位题批次自身也覆盖 110 / 110。",
        "",
    ]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(
        f"gap_supplement_done questions={len(questions)} valid={valid} "
        f"answers={dict(answers)} review={dict(review)} failures={failures}"
    )


if __name__ == "__main__":
    main()
