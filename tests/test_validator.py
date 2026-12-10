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
from core.schemas import MCQuestion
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
