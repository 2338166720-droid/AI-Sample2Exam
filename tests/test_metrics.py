"""第四周步骤3：实验指标统计工具 + 统一失败原因分类 单元测试。"""
from __future__ import annotations

import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.validate_agent import ValidateAgent
from core.api_models import ValidateQuestionRequest
from core.metrics import ExperimentMetrics
from core.schemas import DifficultyLevel, DifficultyParams, MCQuestion, ValidationReport
from core.validator import CATEGORY_TO_LABEL, FAILURE_CATEGORIES


def make_question(idx, knowledge_point="栈的定义与操作", difficulty=DifficultyLevel.MEDIUM):
    return MCQuestion(
        question_id=f"Q{idx}",
        stem=f"关于「{knowledge_point}」的测试题 {idx}",
        options={"A": "选项A", "B": "选项B", "C": "选项C", "D": "选项D"},
        answer="A",
        knowledge_point=knowledge_point,
        difficulty=difficulty,
        analysis="测试解析内容",
    )


def _reports(questions):
    agent = ValidateAgent()
    return [
        agent.run(ValidateQuestionRequest(question=q)).data for q in questions
    ]


def test_six_failure_categories_defined():
    assert len(FAILURE_CATEGORIES) == 6
    assert set(FAILURE_CATEGORIES) == {
        "schema_error", "answer_error", "knowledge_mismatch",
        "semantic_duplicate", "option_conflict", "code_run_error",
    }


def test_category_to_label_mapping():
    assert CATEGORY_TO_LABEL["schema"] == "schema_error"
    assert CATEGORY_TO_LABEL["answer_consistency"] == "answer_error"
    assert CATEGORY_TO_LABEL["knowledge_match"] == "knowledge_mismatch"
    assert CATEGORY_TO_LABEL["misconception_tag"] == "knowledge_mismatch"
    assert CATEGORY_TO_LABEL["analysis"] == "answer_error"


def test_calculate_batch_metrics():
    questions = [
        make_question(1, knowledge_point="栈的定义与操作", difficulty=DifficultyLevel.EASY),
        make_question(2, knowledge_point="队列的定义与操作", difficulty=DifficultyLevel.MEDIUM),
        make_question(3, knowledge_point="默认知识点", difficulty=DifficultyLevel.HARD),  # 非法 → invalid
    ]
    reports = _reports(questions)
    metrics = ExperimentMetrics.calculate_batch_metrics(questions, reports)

    assert metrics["overall"]["total"] == 3
    assert metrics["overall"]["passed"] == 2
    assert metrics["overall"]["pass_rate"] == round(2 / 3, 4)
    # 失败类型分布：6 类齐全，knowledge_mismatch 有 1 条
    assert set(metrics["fail_category_distribution"].keys()) == set(FAILURE_CATEGORIES)
    assert metrics["fail_category_distribution"]["knowledge_mismatch"]["count"] >= 1
    # 占比求和为 1（有失败时）
    total_ratio = sum(v["ratio"] for v in metrics["fail_category_distribution"].values())
    assert abs(total_ratio - 1.0) < 1e-6
    # 知识点覆盖：覆盖了 2 个知识点
    assert metrics["knowledge_coverage"]["covered"] == 2
    assert metrics["knowledge_coverage"]["total"] == 110
    # 难度分布
    assert metrics["difficulty_distribution"]["easy"] == 1
    assert metrics["difficulty_distribution"]["medium"] == 1
    assert metrics["difficulty_distribution"]["hard"] == 1
    # 失败样例
    assert len(metrics["failure_samples"]) == 1
    assert metrics["failure_samples"][0]["fail_category"] == "knowledge_mismatch"


def test_group_by_dimension():
    questions = [
        make_question(1, knowledge_point="栈的定义与操作", difficulty=DifficultyLevel.EASY),
        make_question(2, knowledge_point="栈的定义与操作", difficulty=DifficultyLevel.HARD),
        make_question(3, knowledge_point="队列的定义与操作", difficulty=DifficultyLevel.EASY),
    ]
    by_difficulty = ExperimentMetrics.group_by_dimension(questions, "difficulty")
    assert by_difficulty == {"easy": 2, "hard": 1}
    by_kp = ExperimentMetrics.group_by_dimension(questions, "knowledge_point")
    assert by_kp == {"栈的定义与操作": 2, "队列的定义与操作": 1}


def test_generate_markdown_report_modules():
    questions = [make_question(1), make_question(2, knowledge_point="默认知识点")]
    reports = _reports(questions)
    metrics = ExperimentMetrics.calculate_batch_metrics(questions, reports)
    md = ExperimentMetrics.generate_markdown_report(metrics)
    for module in ("整体概览", "失败原因分布", "难度分布", "知识点覆盖", "典型失败样例"):
        assert module in md


# ---------- 边界场景：0%、100%、空输入、样例截断 ----------
def _report(question_id: str, valid: bool, confidence: float = 1.0, category: str | None = None):
    return ValidationReport(
        question_id=question_id,
        is_valid=valid,
        schema_valid=valid,
        answer_unique=valid,
        semantic_duplicate=True,
        knowledge_match=valid,
        fail_reasons=[] if valid else ["测试失败"],
        confidence_score=confidence,
        fail_categories={category: 1} if category else None,
        validation_status="valid" if valid else "invalid",
    )


def test_metrics_empty_input_boundary():
    metrics = ExperimentMetrics.calculate_batch_metrics([], [])
    assert metrics["overall"] == {
        "total": 0,
        "passed": 0,
        "pass_rate": 0.0,
        "avg_confidence": 0.0,
    }
    assert all(item["count"] == 0 and item["ratio"] == 0.0 for item in metrics["fail_category_distribution"].values())
    assert metrics["knowledge_coverage"]["covered"] == 0
    assert metrics["knowledge_coverage"]["coverage_rate"] == 0.0
    assert metrics["difficulty_distribution"] == {}
    assert metrics["discrimination_distribution"] == {"low": 0, "medium": 0, "high": 0}
    assert metrics["failure_samples"] == []
    # 空输入渲染报告不报错
    assert "无失败样例" in ExperimentMetrics.generate_markdown_report(metrics)


def test_metrics_pass_rate_100_percent():
    questions = [make_question(1), make_question(2)]
    reports = [_report("Q1", True), _report("Q2", True)]
    metrics = ExperimentMetrics.calculate_batch_metrics(questions, reports)
    assert metrics["overall"]["pass_rate"] == 1.0
    assert metrics["overall"]["passed"] == 2
    assert all(item["ratio"] == 0.0 for item in metrics["fail_category_distribution"].values())
    assert metrics["failure_samples"] == []


def test_metrics_pass_rate_0_percent_and_ratio_boundary():
    questions = [make_question(1), make_question(2)]
    reports = [
        _report("Q1", False, category="knowledge_mismatch"),
        _report("Q2", False, category="answer_error"),
    ]
    metrics = ExperimentMetrics.calculate_batch_metrics(questions, reports)
    assert metrics["overall"]["pass_rate"] == 0.0
    assert metrics["overall"]["passed"] == 0
    # 两个分类各 1 条：占比各 50%，合计 100%
    assert metrics["fail_category_distribution"]["knowledge_mismatch"] == {"count": 1, "ratio": 0.5}
    assert metrics["fail_category_distribution"]["answer_error"] == {"count": 1, "ratio": 0.5}
    assert abs(sum(v["ratio"] for v in metrics["fail_category_distribution"].values()) - 1.0) < 1e-6
    assert len(metrics["failure_samples"]) == 2


def test_metrics_failure_samples_capped_and_discrimination_buckets():
    questions = [make_question(i, knowledge_point="栈的定义与操作") for i in range(12)]
    reports = [
        _report(f"Q{i}", False, category="knowledge_mismatch") for i in range(12)
    ]
    params = [
        DifficultyParams(
            question_id=f"Q{i}",
            difficulty_value=0.0,
            discrimination=discrimination,
            predict_accuracy=0.8,
            calibrate_method="test",
            calibration_status="completed",
        )
        for i, discrimination in enumerate([0.2, 0.5, 1.0])
    ]
    metrics = ExperimentMetrics.calculate_batch_metrics(questions, reports, params)
    assert len(metrics["failure_samples"]) == ExperimentMetrics.MAX_FAILURE_SAMPLES
    assert metrics["discrimination_distribution"] == {"low": 1, "medium": 1, "high": 1}


def test_percentage_formatting_edges():
    assert ExperimentMetrics._pct(0.0) == "0.00%"
    assert ExperimentMetrics._pct(1.0) == "100.00%"
    assert ExperimentMetrics._pct(0.1234) == "12.34%"
    assert ExperimentMetrics._pct(1.234) == "123.40%"
