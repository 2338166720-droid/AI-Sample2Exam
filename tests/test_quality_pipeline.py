"""第四周步骤1：验证-校准-审核三级状态流转 单元测试。

覆盖单题全流程、验证失败标记 invalid 且跳过校准、批量处理、
低置信度标记 pending_review、三级状态阈值分类。
"""
from __future__ import annotations

import os
import random
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.quality_pipeline import ConfidenceLevel, QualityPipeline, ReviewStatus
from core.schemas import DifficultyLevel, MCQuestion


def make_question(
    idx: int = 1,
    knowledge_point: str = "栈的定义与操作",
    difficulty: DifficultyLevel = DifficultyLevel.MEDIUM,
    analysis: str = "栈是后进先出 LIFO。",
) -> MCQuestion:
    return MCQuestion(
        question_id=f"Q{idx}",
        stem=f"关于「{knowledge_point}」的测试题 {idx}",
        options={"A": "选项A", "B": "选项B", "C": "选项C", "D": "选项D"},
        answer="A",
        knowledge_point=knowledge_point,
        difficulty=difficulty,
        analysis=analysis,
    )


def test_single_question_pipeline_passes():
    random.seed(42)
    result = QualityPipeline.process_single_question(make_question())

    assert result["question_id"] == "Q1"
    assert result["review_status"] in ("valid", "pending_review")
    assert result["confidence_level"] in ("high", "medium", "low")
    assert result["difficulty_params"] is not None
    assert result["validation_report"]["is_valid"] is True
    assert result["pipeline_steps"] == ["validation", "calibration"]
    assert result["elapsed_time"] >= 0.0
    assert 0.0 <= result["combined_confidence"] <= 1.0


def test_validation_failed_skips_calibration():
    result = QualityPipeline.process_single_question(
        make_question(knowledge_point="默认知识点")  # 知识点不在库内 → 验证失败
    )

    assert result["review_status"] == "invalid"
    assert result["confidence_level"] == "low"
    assert result["difficulty_params"] is None  # 未进入校准
    assert result["pipeline_steps"] == ["validation"]
    assert result["fail_reasons"]


def test_batch_process_returns_all():
    random.seed(7)
    questions = [
        make_question(1, difficulty=DifficultyLevel.EASY),
        make_question(2, difficulty=DifficultyLevel.MEDIUM),
        make_question(3, difficulty=DifficultyLevel.HARD),
        make_question(4, knowledge_point="默认知识点"),  # 验证失败
    ]
    results = QualityPipeline.batch_process(questions)

    assert len(results) == 4
    assert {r["question_id"] for r in results} == {"Q1", "Q2", "Q3", "Q4"}
    failed = next(r for r in results if r["question_id"] == "Q4")
    assert failed["review_status"] == "invalid"
    assert failed["difficulty_params"] is None


def test_low_calibration_confidence_marks_pending_review(monkeypatch):
    def zero_confidence(cls, params):
        return 0.0

    monkeypatch.setattr(QualityPipeline, "_calibration_confidence", classmethod(zero_confidence))

    random.seed(11)
    result = QualityPipeline.process_single_question(make_question())
    # 验证通过（1.0），校准置信度 0.0 → 综合 0.5 < 0.6 → pending_review
    assert result["review_status"] == "pending_review"
    assert result["combined_confidence"] < QualityPipeline.REVIEW_PENDING_THRESHOLD


def test_classify_three_levels():
    # ≥0.8 → valid/high
    status, level = QualityPipeline._classify(0.9)
    assert status == ReviewStatus.VALID
    assert level == ConfidenceLevel.HIGH
    # 0.6~0.8 → pending_review/medium
    status, level = QualityPipeline._classify(0.7)
    assert status == ReviewStatus.PENDING_REVIEW
    assert level == ConfidenceLevel.MEDIUM
    # <0.6 → pending_review/low（验证通过时低置信入审核）
    status, level = QualityPipeline._classify(0.5)
    assert status == ReviewStatus.PENDING_REVIEW
    assert level == ConfidenceLevel.LOW
