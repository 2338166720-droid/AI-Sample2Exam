"""全量题库验证脚本（第四周步骤 A）。

读取胡金燕 jsonl 题库格式，适配为 MCQuestion，批量执行验证 + IRT 校准，
调用指标统计工具生成全维度统计，并自动生成标准化 Markdown 验证报告落盘。

设计要点：
1. 复用 ValidateAgent / CalibrateAgent / ExperimentMetrics，不重复实现校验与校准能力；
2. 全量验证使用 ``frozen_bank_audit`` 模式，并把整库作为语义查重对比池，
   避免分块导致跨来源重复题漏检；
3. IRT 校准只对验证通过的题目执行，并按块（默认 50 题）批量估计——
   一次性对 300 题做 girth 2PL 边际极大似然会超时，分块后既保证区分度可估，
   又控制单次耗时；
4. 单题适配 / 验证 / 校准异常均被兜底，任一坏数据不影响整体流程，满足稳定性优先约束。

用法：
    python scripts/validate_question_bank.py \
        --bank dyh_handoff/408_question_bank_v3.jsonl \
        --output reports/week4_bank_validation_report.md
"""
import argparse
import html
import json
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agent.calibrate_agent import CalibrateAgent
from agent.validate_agent import ValidateAgent
from core.api_models import CalibrateDifficultyRequest, ValidateQuestionRequest
from core.metrics import ExperimentMetrics
from core.schemas import (
    BloomLevel,
    DifficultyLevel,
    DifficultyParams,
    MCQuestion,
    QuestionType,
    ValidationReport,
)
from core.validator import QuestionValidator
from utils.logger import logger, new_request_id, request_context

# 内部题型 → MCQuestion 题型
QUESTION_TYPE_MAP = {
    "single_choice": QuestionType.SINGLE_CHOICE,
    "单选题": QuestionType.SINGLE_CHOICE,
    "multiple_choice": QuestionType.MULTIPLE_CHOICE,
    "多选题": QuestionType.MULTIPLE_CHOICE,
    "true_false": QuestionType.TRUE_FALSE,
    "判断题": QuestionType.TRUE_FALSE,
    "short_answer": QuestionType.SHORT_ANSWER,
    "简答题": QuestionType.SHORT_ANSWER,
    "programming": QuestionType.PROGRAMMING,
    "编程题": QuestionType.PROGRAMMING,
}

# 难度（数字 1-5 / 字符串）→ DifficultyLevel
DIFFICULTY_MAP = {
    1: DifficultyLevel.EASY,
    2: DifficultyLevel.EASY,
    3: DifficultyLevel.MEDIUM,
    4: DifficultyLevel.HARD,
    5: DifficultyLevel.HARD,
    "1": DifficultyLevel.EASY,
    "2": DifficultyLevel.EASY,
    "3": DifficultyLevel.MEDIUM,
    "4": DifficultyLevel.HARD,
    "5": DifficultyLevel.HARD,
    "easy": DifficultyLevel.EASY,
    "medium": DifficultyLevel.MEDIUM,
    "hard": DifficultyLevel.HARD,
}

_BLOOM_VALUES = {level.value for level in BloomLevel}


def _plain_text(value) -> str:
    """None 安全 + HTML 转纯文本（题库种子题含 stem_html / explanation_html）。"""
    if value is None:
        return ""
    text = str(value)
    if "<" not in text:
        return re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</p>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def load_jsonl(bank_path: str) -> List[Dict[str, Any]]:
    """逐行读取 jsonl 题库；空行跳过。"""
    records: List[Dict[str, Any]] = []
    with open(bank_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def record_to_mc_question(record: Dict[str, Any]) -> MCQuestion:
    """内部 408 题库记录 → MCQuestion（对齐 dyh_validation_adapter 字段映射）。"""
    options_raw = record.get("options")
    if isinstance(options_raw, dict):
        options = {str(k): _plain_text(v) for k, v in options_raw.items()}
    elif isinstance(options_raw, list):
        options = {}
        for i, item in enumerate(options_raw):
            if isinstance(item, dict):
                options[str(item.get("label"))] = _plain_text(item.get("text", ""))
            else:
                options[chr(ord("A") + i)] = _plain_text(item)
    else:
        options = {}

    qtype_raw = str(record.get("question_type") or "single_choice").strip().lower()
    question_type = QUESTION_TYPE_MAP.get(qtype_raw, QuestionType.SINGLE_CHOICE)

    diff_raw = record.get("difficulty_level") or record.get("difficulty")
    difficulty = DIFFICULTY_MAP.get(diff_raw)
    if difficulty is None:
        difficulty = DifficultyLevel.MEDIUM

    bloom_raw = _plain_text(record.get("bloom_level")).lower()
    bloom_level = bloom_raw if bloom_raw in _BLOOM_VALUES else BloomLevel.UNDERSTAND.value

    stem = _plain_text(record.get("stem_text") or record.get("stem"))
    knowledge_point = _plain_text(
        record.get("primary_kp_name") or record.get("knowledge_point") or record.get("kp_name")
    )
    analysis = _plain_text(
        record.get("explanation_text")
        or record.get("analysis")
        or record.get("explanation_html")
    )
    source_type = _plain_text(record.get("source_type") or record.get("source")) or "ai_generated"

    return MCQuestion(
        question_id=str(record.get("question_id") or record.get("id") or ""),
        question_type=question_type,
        stem=stem,
        options=options,
        answer=str(record.get("answer") or ""),
        knowledge_point=knowledge_point,
        difficulty=difficulty,
        bloom_level=bloom_level,
        misconception_tag=_plain_text(
            record.get("misconception_tag") or record.get("misconception_tag_id")
        )
        or None,
        analysis=analysis or None,
        source=source_type,
        primary_kp_id=_plain_text(record.get("primary_kp_id")),
        misconception_tag_id=_plain_text(record.get("misconception_tag_id")) or None,
        subject=_plain_text(record.get("subject")),
        year=record.get("year"),
        question_number=record.get("question_number"),
        generation_status=_plain_text(record.get("generation_status")) or "candidate",
        validation_status=_plain_text(record.get("validation_status")) or "pending",
        source_type=source_type,
        generation_trace=record.get("generation_trace"),
        is_placeholder=bool(record.get("is_placeholder", False)),
        placeholder_reason=record.get("placeholder_reason"),
    )


def _safe_adapt(record: Dict[str, Any], index: int) -> Tuple[MCQuestion, Optional[str]]:
    """单条记录适配兜底：失败时构造一个必然触发 schema 校验的占位题，保证计数不丢失。"""
    try:
        return record_to_mc_question(record), None
    except Exception as exc:  # 坏数据不阻断全量流程
        logger.warning(f"[bank_validation] 第 {index} 条记录适配失败，按 invalid 处理: {exc}")
        placeholder = MCQuestion(
            question_id=str(record.get("question_id") or record.get("id") or f"BROKEN-{index}"),
            stem="题库记录适配失败（字段缺失或格式异常）",
            options={"A": "占位选项A", "B": "占位选项B"},
            answer="A",
            knowledge_point="",
            difficulty=DifficultyLevel.MEDIUM,
            analysis=None,
            source_type="adapter_failed",
        )
        return placeholder, str(exc)


def _invalid_report(question_id: str, reason: str) -> ValidationReport:
    """验证 Agent 异常时构造 invalid 报告，保证指标统计口径完整。"""
    return ValidationReport(
        question_id=question_id,
        is_valid=False,
        schema_valid=False,
        answer_unique=False,
        semantic_duplicate=False,
        knowledge_match=False,
        fail_reasons=[reason],
        confidence_score=0.0,
        validate_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        fail_categories={"schema_error": 1},
        validation_status="invalid",
    )


def validate_all(
    questions: List[MCQuestion], use_cache: bool = True
) -> List[ValidationReport]:
    """全量验证：整库作为对比池，frozen_bank_audit 模式排除同源重复。"""
    agent = ValidateAgent()
    reports: List[ValidationReport] = []
    for question in questions:
        response = agent.run(
            ValidateQuestionRequest(
                question=question,
                question_pool=questions,
                mode="frozen_bank_audit",
                use_cache=use_cache,
            )
        )
        if response.success and response.data is not None:
            reports.append(response.data)
        else:
            reports.append(
                _invalid_report(
                    question.question_id or "temp",
                    f"验证 Agent 执行失败：{response.msg}",
                )
            )
    return reports


def calibrate_valid(
    questions: List[MCQuestion],
    reports: List[ValidationReport],
    chunk_size: int = 50,
    seed: Optional[int] = 42,
    use_cache: bool = True,
) -> Tuple[List[Optional[DifficultyParams]], Dict[str, Any]]:
    """对验证通过的题目分块执行 IRT 校准。

    :return: (与 questions 等长的参数列表，缺失项为 None；校准摘要)
    """
    params_full: List[Optional[DifficultyParams]] = [None] * len(questions)
    valid_indices = [i for i, r in enumerate(reports) if r.is_valid]
    summary: Dict[str, Any] = {
        "valid_total": len(valid_indices),
        "calibrated": 0,
        "failed": 0,
        "methods": [],
        "chunk_size": chunk_size,
        "seed": seed,
    }
    if not valid_indices:
        return params_full, summary

    agent = CalibrateAgent()
    methods = set()
    for chunk_no, start in enumerate(range(0, len(valid_indices), chunk_size)):
        chunk_indices = valid_indices[start : start + chunk_size]
        chunk_questions = [questions[i] for i in chunk_indices]
        response = agent.run(
            CalibrateDifficultyRequest(
                questions=chunk_questions,
                seed=None if seed is None else seed + chunk_no,
                use_cache=use_cache,
            )
        )
        if not response.success or not response.data:
            summary["failed"] += len(chunk_indices)
            logger.warning(
                f"[bank_validation] 校准分块 {chunk_no} 失败（{len(chunk_indices)} 题）："
                f"{response.msg}"
            )
            continue
        for offset, params in enumerate(response.data):
            if offset < len(chunk_indices):
                params_full[chunk_indices[offset]] = params
                methods.add(params.calibrate_method)
                summary["calibrated"] += 1
        summary["failed"] += max(0, len(chunk_indices) - len(response.data))

    summary["methods"] = sorted(methods)
    return params_full, summary


_WARNING_RULES = (
    ("draft_tag", "仍为通用模板"),
    ("image_risk", "无图硬约束"),
    ("option_ambiguity", "文本与标签同名"),
    ("answer_analysis_inconsistency", "不一致"),
    ("distractor_relevance", "干扰项"),
    ("option_containment", "语义包含"),
)


def _classify_warning(warning: str) -> str:
    for label, keyword in _WARNING_RULES:
        if keyword in warning:
            return label
    return "other"


def _source_distribution(questions: List[MCQuestion]) -> Dict[str, int]:
    counter: Counter = Counter(q.source_type or "unknown" for q in questions)
    return dict(counter.most_common())


def _question_type_distribution(questions: List[MCQuestion]) -> Dict[str, int]:
    counter: Counter = Counter(q.question_type.value for q in questions)
    return dict(counter.most_common())


def _warning_distribution(reports: List[ValidationReport]) -> Dict[str, int]:
    counter: Counter = Counter()
    for report in reports:
        for warning in report.warnings or []:
            counter[_classify_warning(warning)] += 1
    return dict(counter.most_common())


def _notice_distribution(reports: List[ValidationReport]) -> Dict[str, int]:
    """已知基线提示分布（如回退占位题的 draft 标签），不计入 warnings。"""
    counter: Counter = Counter()
    for report in reports:
        for notice in getattr(report, "notices", None) or []:
            counter[_classify_warning(notice)] += 1
    return dict(counter.most_common())


def _batch_duplicate_audit(
    questions: List[MCQuestion], threshold: float = 0.8, max_samples: int = 10
) -> Dict[str, Dict[str, Any]]:
    """同源批内查重（补充审计）。

    ``frozen_bank_audit`` 会排除同源题目，因此验证报告里的 semantic_duplicate=0
    只代表跨来源无重复。本函数按 source_type 分组，对同源题目做字符二元组相似度
    审计，补充说明批内重复情况。
    """
    groups: Dict[str, List[MCQuestion]] = defaultdict(list)
    for question in questions:
        groups[question.source_type or "unknown"].append(question)

    result: Dict[str, Dict[str, Any]] = {}
    for source, items in groups.items():
        grams = [QuestionValidator._char_bigrams(q.stem) for q in items]
        pairs: List[Tuple[float, str, str]] = []
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                inter = len(grams[i] & grams[j])
                if not inter:
                    continue
                sim = 2 * inter / (len(grams[i]) + len(grams[j]))
                if sim >= threshold:
                    pairs.append((round(sim, 3), items[i].question_id, items[j].question_id))
        pairs.sort(reverse=True)
        result[source] = {
            "count": len(items),
            "duplicate_pairs": len(pairs),
            "max_similarity": pairs[0][0] if pairs else 0.0,
            "samples": pairs[:max_samples],
        }
    return result


def _discrimination_section(
    metrics: Dict[str, Any], params: List[DifficultyParams], calibration_summary: Dict[str, Any]
) -> List[str]:
    """区分度 / IRT 校准摘要段落。"""
    dist = metrics.get("discrimination_distribution", {})
    lines = [
        "## 区分度分布（IRT 2PL）",
        "",
        f"- 统计范围：验证通过且校准成功 {len(params)} 题"
        f"（验证通过 {calibration_summary['valid_total']} 题）",
        f"- 校准方法：{', '.join(calibration_summary['methods']) or '无'}",
        f"- 低区分度 a < 0.5：{dist.get('low', 0)} 题",
        f"- 中区分度 0.5 ≤ a < 1.0：{dist.get('medium', 0)} 题",
        f"- 高区分度 a ≥ 1.0：{dist.get('high', 0)} 题",
    ]
    if params:
        b_values = [p.difficulty_value for p in params]
        accuracies = [p.predict_accuracy for p in params]
        lines.extend(
            [
                f"- 难度参数 b：最小 {min(b_values):.3f}，最大 {max(b_values):.3f}，"
                f"均值 {sum(b_values) / len(b_values):.3f}",
                f"- 预测正确率均值：{sum(accuracies) / len(accuracies):.4f}",
            ]
        )
    lines.append("")
    return lines


def _batch_duplicate_section(questions: List[MCQuestion]) -> List[str]:
    audit = _batch_duplicate_audit(questions)
    lines = [
        "## 同源批内查重（补充审计）",
        "",
        "> `frozen_bank_audit` 会排除同源题目，验证报告的 `semantic_duplicate=0` "
        "只代表跨来源无重复；本表按来源单独检查批内重复（字符二元组相似度阈值 0.8）。",
        "",
        "| 来源 | 题数 | ≥0.8 重复对 | 最大相似度 |",
        "| --- | ---: | ---: | ---: |",
    ]
    for source, item in sorted(audit.items(), key=lambda pair: -pair[1]["duplicate_pairs"]):
        lines.append(
            f"| {source} | {item['count']} | {item['duplicate_pairs']} | "
            f"{item['max_similarity']} |"
        )
    samples = [
        (source, sample)
        for source, item in audit.items()
        for sample in item["samples"]
    ]
    if samples:
        lines.extend(["", "典型重复对："])
        for source, (similarity, first, second) in samples[:10]:
            lines.append(f"- [{source}] {first} ↔ {second}（相似度 {similarity}）")
    lines.append("")
    return lines


def _warning_section(reports: List[ValidationReport]) -> List[str]:
    warnings = _warning_distribution(reports)
    lines = ["## 警告分布（warning，不判 invalid）", ""]
    if warnings:
        lines.extend(["| 警告类型 | 条数 |", "| --- | ---: |"])
        for label, count in warnings.items():
            lines.append(f"| {label} | {count} |")
    else:
        lines.append("- 无警告（0 条）")
    lines.append("")
    return lines


def _notice_section(reports: List[ValidationReport]) -> List[str]:
    notices = _notice_distribution(reports)
    lines = ["## 已知基线提示（notice，不计入警告、不判 invalid）", ""]
    if notices:
        lines.extend(["| 提示类型 | 条数 | 说明 |", "| --- | ---: | --- |"])
        lines.append(
            f"| draft_tag | {notices.get('draft_tag', 0)} | "
            "回退模板题/占位题使用 draft 标签，HJY 已确认为已知数据问题，前端默认过滤 |"
        )
        for label, count in notices.items():
            if label != "draft_tag":
                lines.append(f"| {label} | {count} | — |")
    else:
        lines.append("- 无已知提示")
    lines.append("")
    return lines


def _render_report(
    bank_path: str,
    questions: List[MCQuestion],
    reports: List[ValidationReport],
    params: List[Optional[DifficultyParams]],
    metrics: Dict[str, Any],
    calibration_summary: Dict[str, Any],
    adapter_errors: List[str],
    elapsed: float,
    bank_label: Optional[str] = None,
) -> str:
    """渲染标准化 Markdown 报告（固定 5 模块 + 区分度 + 警告/提示分布）。"""
    calibrated_params = [p for p in params if p is not None]
    sources = "、".join(f"{k} {v}" for k, v in _source_distribution(questions).items())
    qtypes = "、".join(f"{k} {v}" for k, v in _question_type_distribution(questions).items())
    placeholder_count = sum(1 for q in questions if q.is_placeholder)

    header = [
        "# 第四周全量题库验证报告",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 题库文件：`{bank_label or bank_path}`（{len(questions)} 题）",
        "- 验证模式：`frozen_bank_audit`（冻结题库审计，整库作为语义查重对比池）",
        f"- 校准配置：IRT 2PL，分块 {calibration_summary['chunk_size']} 题，"
        f"模拟学生 200 人/块，seed={calibration_summary.get('seed')}（可复现）",
        f"- 来源分布：{sources}",
        f"- 题型分布：{qtypes}",
        f"- 已标记占位题：{placeholder_count} 题（is_placeholder=true，前端默认过滤）",
        f"- 全量耗时：{elapsed:.2f}s",
        "",
        "> 说明：难度分布按题库 difficulty_level（1–5 映射 easy/medium/hard）统计；"
        "100 道种子题在接口/前端仍按 `unlabeled` 展示。"
        "区分度统计仅覆盖验证通过且校准成功的题目。",
        "",
    ]
    if adapter_errors:
        header.extend(
            [
                f"> 数据适配告警：{len(adapter_errors)} 条记录字段异常，已按 invalid 计入统计，"
                "明细见脚本日志。",
                "",
            ]
        )

    # 复用指标工具的标准 5 模块渲染，去掉其通用一级标题
    body = ExperimentMetrics.generate_markdown_report(metrics).split("\n", 1)[1].lstrip("\n")

    # 在「典型失败样例」之前插入区分度、警告与已知提示，保持样例作为结尾
    marker = "## 典型失败样例"
    inserted = _discrimination_section(metrics, calibrated_params, calibration_summary)
    inserted += [""] + _warning_section(reports)
    inserted += [""] + _notice_section(reports)
    inserted += [""] + _batch_duplicate_section(questions)
    if marker in body:
        before, after = body.split(marker, 1)
        body = before + "\n".join(inserted) + "\n" + marker + after
    else:
        body = body + "\n" + "\n".join(inserted) + "\n"

    return "\n".join(header) + "\n" + body.rstrip() + "\n"


def run_bank_validation(
    bank_path: str,
    report_output_path: str,
    chunk_size: int = 50,
    seed: Optional[int] = 42,
    limit: Optional[int] = None,
    bank_label: Optional[str] = None,
    use_cache: bool = True,
    usable_only: bool = False,
) -> Dict[str, Any]:
    """全量验证入口：读取题库 → 验证 → 分块校准 → 指标统计 → Markdown 报告。"""
    started = time.perf_counter()

    # 1. 读取并适配题库（单条异常兜底）
    records = load_jsonl(bank_path)
    if usable_only:
        records = [
            record
            for record in records
            if not record.get("is_placeholder")
            and record.get("source_type") != "kg_rag_deterministic_fallback"
        ]
    if limit:
        records = records[:limit]
    questions: List[MCQuestion] = []
    adapter_errors: List[str] = []
    for idx, record in enumerate(records):
        question, error = _safe_adapt(record, idx)
        questions.append(question)
        if error:
            adapter_errors.append(question.question_id)

    logger.info(f"[bank_validation] 题库读取完成：{len(questions)} 题（适配异常 {len(adapter_errors)} 条）")

    # 2. 全量验证 + 3. 验证通过题目分块校准
    reports = validate_all(questions, use_cache=use_cache)
    params_full, calibration_summary = calibrate_valid(
        questions, reports, chunk_size=chunk_size, seed=seed, use_cache=use_cache
    )

    # 4. 计算全量实验指标
    metrics = ExperimentMetrics.calculate_batch_metrics(
        questions,
        reports,
        difficulty_params=[p for p in params_full if p is not None],
    )

    # 5. 生成 Markdown 报告并落盘
    elapsed = time.perf_counter() - started
    report = _render_report(
        bank_path,
        questions,
        reports,
        params_full,
        metrics,
        calibration_summary,
        adapter_errors,
        elapsed,
        bank_label=bank_label,
    )
    output_path = Path(report_output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report, encoding="utf-8")

    logger.info(
        f"[bank_validation] 完成：总题数 {metrics['overall']['total']}，"
        f"通过 {metrics['overall']['passed']}，校准 {calibration_summary['calibrated']}，"
        f"耗时 {elapsed:.2f}s，报告 {output_path}"
    )
    return metrics


def main():
    parser = argparse.ArgumentParser(description="全量题库验证（第四周步骤 A）")
    parser.add_argument("--bank", required=True, help="胡金燕 jsonl 题库路径")
    parser.add_argument("--output", required=True, help="Markdown 报告输出路径")
    parser.add_argument("--chunk-size", type=int, default=50, help="IRT 校准分块大小（默认 50）")
    parser.add_argument("--seed", type=int, default=42, help="模拟作答随机种子（默认 42）")
    parser.add_argument("--limit", type=int, default=None, help="仅验证前 N 题（冒烟测试用）")
    parser.add_argument(
        "--bank-label", default=None, help="报告中显示的题库来源（默认同 --bank）"
    )
    parser.add_argument("--no-cache", action="store_true", help="关闭验证/校准结果缓存")
    parser.add_argument(
        "--usable-only",
        action="store_true",
        help="仅验证对外可用题（排除 is_placeholder / 回退题，默认 184 题）",
    )
    parser.add_argument("--request-id", default=None, help="指定请求 ID（默认自动生成）")
    parser.add_argument("--quiet", action="store_true", help="关闭 INFO 日志输出")
    args = parser.parse_args()

    if args.quiet:
        from loguru import logger as _loguru

        _loguru.remove()

    with request_context(args.request_id or new_request_id("bank")):
        metrics = run_bank_validation(
            args.bank,
            args.output,
            chunk_size=args.chunk_size,
            seed=args.seed,
            limit=args.limit,
            bank_label=args.bank_label,
            use_cache=not args.no_cache,
            usable_only=args.usable_only,
        )
    print(f"验证完成：总题数 {metrics['overall']['total']}，通过率 {metrics['overall']['pass_rate']}")
    print(f"报告已输出到：{args.output}")


if __name__ == "__main__":
    main()
