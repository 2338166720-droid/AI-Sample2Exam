"""第三周步骤1：多维度自动验证模块升级 单元测试。

覆盖 4 维度校验（Schema / 答案一致性 / 知识点命中 / 语义查重）+ 选项冲突，
以及 ValidateAgent 集成后的分类统计与量化输出。
"""
from __future__ import annotations

import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.validate_agent import ValidateAgent
from core.api_models import ValidateQuestionRequest
from core.quality_pipeline import ConfidenceLevel, QualityPipeline, ReviewStatus
from core.schemas import (
    BaseResponse,
    DifficultyParams,
    MCQuestion,
    ValidationReport,
)
from core.validator import QuestionValidator


def make_question(
    stem="以下哪种数据结构是先进先出？",
    options=None,
    answer="B",
    knowledge_point="队列的定义与操作",
    analysis="队列是先进先出 FIFO。",
    **kwargs,
) -> MCQuestion:
    options = options or {"A": "栈", "B": "队列", "C": "链表", "D": "树"}
    return MCQuestion(
        stem=stem,
        options=options,
        answer=answer,
        knowledge_point=knowledge_point,
        analysis=analysis,
        **kwargs,
    )


# ---------- 1. Schema 校验 ----------
def test_schema_validate_blocks_invalid_dict():
    ok, msg = QuestionValidator.schema_validate({"stem": "太短"})
    assert ok is False
    assert "Schema校验失败" in msg


def test_schema_validate_accepts_valid_question():
    ok, msg = QuestionValidator.schema_validate(make_question())
    assert ok is True
    assert msg == ""


# ---------- 2. 答案一致性 ----------
def test_answer_consistency_blocks_duplicate_answer_content():
    q = make_question(options={"A": "队列", "B": "队列", "C": "链表", "D": "树"}, answer="A")
    assert QuestionValidator.check_answer(q) != ""


# ---------- 3. 知识点命中 ----------
def test_knowledge_match_hits_canonical_name():
    hit, score = QuestionValidator.knowledge_match_validate(make_question())
    assert hit is True
    assert score == 1.0


def test_knowledge_match_normalizes_kp_id_and_alias():
    by_id = make_question(knowledge_point="KP-006")
    assert QuestionValidator.knowledge_match_validate(by_id) == (True, 1.0)
    by_alias = make_question(knowledge_point="队列")
    assert QuestionValidator.knowledge_match_validate(by_alias) == (True, 1.0)


def test_knowledge_match_flags_unknown_point():
    hit, score = QuestionValidator.knowledge_match_validate(
        make_question(knowledge_point="默认知识点")
    )
    assert hit is False
    assert score < 0.5


# ---------- 4. 语义查重 ----------
def test_semantic_duplicate_empty_pool_is_clean():
    is_dup, score = QuestionValidator.semantic_duplicate_validate(make_question(), [])
    assert is_dup is False
    assert score == 0.0


def test_semantic_duplicate_detects_identical_question():
    q = make_question()
    is_dup, score = QuestionValidator.semantic_duplicate_validate(q, [make_question()])
    assert is_dup is True
    assert score == 1.0


# ---------- 5. 选项冲突 ----------
def test_option_conflict_duplicate():
    has_conflict, conflicts = QuestionValidator.option_conflict_validate(
        make_question(options={"A": "队列", "B": "队列", "C": "链表", "D": "树"}, answer="A")
    )
    assert has_conflict is True
    assert any("表述重复" in c for c in conflicts)


def test_option_conflict_combination_options_not_flagged():
    # 组合选项、英文缩写、单选题互斥、否定前缀均为正常形态，不再判冲突（对齐 R021-R028）
    cases = [
        {"A": "仅 I", "B": "仅 I、III", "C": "仅 II、III", "D": "I、II、III"},
        {"A": "ASK", "B": "PSK", "C": "FSK", "D": "DPSK"},
        {"A": "正确", "B": "错误", "C": "链表", "D": "树"},
        {
            "A": "能保证进程互斥进入临界区，会出现饥饿",
            "B": "不能保证进程互斥进入临界区，会出现饥饿",
            "C": "能保证进程互斥进入临界区，不会出现饥饿",
            "D": "不能保证进程互斥进入临界区，不会出现饥饿",
        },
    ]
    for options in cases:
        has_conflict, conflicts = QuestionValidator.option_conflict_validate(
            make_question(options=options, answer="A")
        )
        assert has_conflict is False, f"不应判冲突: {conflicts}"


def test_option_conflict_clean():
    has_conflict, conflicts = QuestionValidator.option_conflict_validate(make_question())
    assert has_conflict is False
    assert conflicts == []


# ---------- 6. ValidateAgent 集成：分类统计 + 量化输出 ----------
def test_agent_valid_question_passes_all_dimensions():
    resp = ValidateAgent().run(ValidateQuestionRequest(question=make_question()))
    assert resp.success is True
    report = resp.data
    assert report.is_valid is True
    assert report.schema_valid is True
    assert report.answer_unique is True
    assert report.knowledge_match is True
    assert report.semantic_duplicate is True
    assert report.confidence_score == 1.0
    assert report.fail_categories is None
    assert report.knowledge_match_score == 1.0


def test_agent_unknown_knowledge_point_flagged_with_category():
    resp = ValidateAgent().run(
        ValidateQuestionRequest(question=make_question(knowledge_point="默认知识点"))
    )
    report = resp.data
    assert report.is_valid is False
    assert report.knowledge_match is False
    assert report.knowledge_match_score < 0.5
    assert report.fail_categories["knowledge_mismatch"] == 1
    assert report.confidence_score < 1.0


def test_agent_duplicate_question_flagged_via_pool():
    q = make_question()
    resp = ValidateAgent().run(
        ValidateQuestionRequest(question=q, question_pool=[make_question()])
    )
    report = resp.data
    assert report.is_valid is False
    assert report.semantic_duplicate is False  # True=通过，此处命中重复 → False
    assert report.semantic_similarity_score >= 0.8
    assert report.fail_categories["semantic_duplicate"] == 1


def test_agent_option_conflict_in_categories():
    resp = ValidateAgent().run(
        ValidateQuestionRequest(
            question=make_question(
                options={"A": "队列", "B": "队列", "C": "链表", "D": "树"},
                answer="A",
            )
        )
    )
    report = resp.data
    assert report.is_valid is False
    assert report.fail_categories["option_conflict"] == 1
    assert report.option_conflicts is not None


# ---------- 7. 失败分类明细 + 异常/边界输入 ----------
def test_agent_failure_categories_and_details_complete():
    # 同时触发知识点不命中 + 缺少解析，验证多分类统计与明细字段完整
    q = make_question(knowledge_point="默认知识点", analysis="")
    report = ValidateAgent().run(ValidateQuestionRequest(question=q)).data
    assert report.is_valid is False
    assert report.validation_status == "invalid"
    assert report.fail_categories["knowledge_mismatch"] >= 1
    assert report.fail_categories["answer_error"] >= 1
    assert report.fail_details
    for detail in report.fail_details:
        assert detail["question_id"] == "temp"
        assert detail["fail_category"] in {
            "schema_error",
            "answer_error",
            "option_conflict",
            "knowledge_mismatch",
            "semantic_duplicate",
            "code_run_error",
        }
        assert detail["reason"]
        assert detail["suggested_action"]


def test_schema_validate_empty_and_malformed_input():
    ok, msg = QuestionValidator.schema_validate({})
    assert ok is False and msg
    ok, msg = QuestionValidator.schema_validate(
        {"stem": "合法的题干内容", "options": {}, "answer": "A"}
    )
    assert ok is False and msg
    # 空知识点：业务校验返回明确原因，不抛异常
    ok, issues = QuestionValidator.business_validate(make_question(knowledge_point=""))
    assert ok is False
    assert any("知识点" in issue for issue in issues)


# ---------- 8. 三级审核状态：高 / 中 / 低置信度映射 ----------
def _fake_report(
    confidence: float, valid: bool = True, question_id: str = "Q1"
) -> ValidationReport:
    return ValidationReport(
        question_id=question_id,
        is_valid=valid,
        schema_valid=valid,
        answer_unique=valid,
        semantic_duplicate=True,
        knowledge_match=valid,
        fail_reasons=[] if valid else ["知识点不命中"],
        confidence_score=confidence,
        fail_categories=None if valid else {"knowledge_mismatch": 1},
        validation_status="valid" if valid else "invalid",
    )


def _fake_params(question_id: str = "Q1", discrimination: float = 1.6) -> DifficultyParams:
    return DifficultyParams(
        question_id=question_id,
        difficulty_value=0.0,
        discrimination=discrimination,
        predict_accuracy=0.8,
        calibrate_method="test",
        calibration_status="completed",
    )


class _FakeValidateAgent:
    def __init__(self, report: ValidationReport):
        self.report = report

    def run(self, request, **kwargs):
        return BaseResponse(success=True, data=self.report)


class _FakeCalibrateAgent:
    def __init__(self, params: DifficultyParams):
        self.params = params
        self.called = False

    def run(self, request, **kwargs):
        self.called = True
        return BaseResponse(success=True, data=[self.params])


def test_quality_pipeline_classify_threshold_boundaries():
    assert QualityPipeline._classify(1.0) == (ReviewStatus.VALID, ConfidenceLevel.HIGH)
    assert QualityPipeline._classify(0.8) == (ReviewStatus.VALID, ConfidenceLevel.HIGH)
    assert QualityPipeline._classify(0.7999) == (
        ReviewStatus.PENDING_REVIEW,
        ConfidenceLevel.MEDIUM,
    )
    assert QualityPipeline._classify(0.6) == (
        ReviewStatus.PENDING_REVIEW,
        ConfidenceLevel.MEDIUM,
    )
    assert QualityPipeline._classify(0.5999) == (
        ReviewStatus.PENDING_REVIEW,
        ConfidenceLevel.LOW,
    )
    assert QualityPipeline._classify(0.0) == (
        ReviewStatus.PENDING_REVIEW,
        ConfidenceLevel.LOW,
    )


def test_quality_pipeline_maps_high_confidence_to_valid(monkeypatch):
    import core.quality_pipeline as pipeline_module

    monkeypatch.setattr(pipeline_module, "_validate_agent", _FakeValidateAgent(_fake_report(0.9)))
    monkeypatch.setattr(pipeline_module, "_calibrate_agent", _FakeCalibrateAgent(_fake_params(discrimination=1.8)))
    result = QualityPipeline.process_single_question(make_question(), use_cache=False)
    # combined = 0.5*0.9 + 0.5*(1.8/2) = 0.9
    assert result["combined_confidence"] == 0.9
    assert result["review_status"] == ReviewStatus.VALID.value
    assert result["confidence_level"] == ConfidenceLevel.HIGH.value


def test_quality_pipeline_maps_medium_confidence_to_pending(monkeypatch):
    import core.quality_pipeline as pipeline_module

    monkeypatch.setattr(pipeline_module, "_validate_agent", _FakeValidateAgent(_fake_report(0.8)))
    monkeypatch.setattr(pipeline_module, "_calibrate_agent", _FakeCalibrateAgent(_fake_params(discrimination=0.8)))
    result = QualityPipeline.process_single_question(make_question(), use_cache=False)
    # combined = 0.5*0.8 + 0.5*0.4 = 0.6
    assert result["combined_confidence"] == 0.6
    assert result["review_status"] == ReviewStatus.PENDING_REVIEW.value
    assert result["confidence_level"] == ConfidenceLevel.MEDIUM.value


def test_quality_pipeline_maps_low_confidence_to_pending(monkeypatch):
    import core.quality_pipeline as pipeline_module

    monkeypatch.setattr(pipeline_module, "_validate_agent", _FakeValidateAgent(_fake_report(0.6)))
    monkeypatch.setattr(pipeline_module, "_calibrate_agent", _FakeCalibrateAgent(_fake_params(discrimination=0.0)))
    result = QualityPipeline.process_single_question(make_question(), use_cache=False)
    # combined = 0.5*0.6 + 0.5*0 = 0.3
    assert result["combined_confidence"] == 0.3
    assert result["review_status"] == ReviewStatus.PENDING_REVIEW.value
    assert result["confidence_level"] == ConfidenceLevel.LOW.value


def test_quality_pipeline_invalid_skips_calibration(monkeypatch):
    import core.quality_pipeline as pipeline_module

    calibrate = _FakeCalibrateAgent(_fake_params())
    monkeypatch.setattr(
        pipeline_module, "_validate_agent", _FakeValidateAgent(_fake_report(0.2, valid=False))
    )
    monkeypatch.setattr(pipeline_module, "_calibrate_agent", calibrate)
    result = QualityPipeline.process_single_question(make_question(), use_cache=False)
    assert calibrate.called is False
    assert result["review_status"] == ReviewStatus.INVALID.value
    assert result["confidence_level"] == ConfidenceLevel.LOW.value
    assert result["difficulty_params"] is None
    assert result["pipeline_steps"] == ["validation"]
