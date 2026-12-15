# -*- coding: utf-8 -*-
"""步骤 4：BlueprintAdapter 组卷约束 + ComposeAgent 约束组卷测试。"""
from __future__ import annotations

import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.compose_agent import ComposeAgent
from core.adapter import BlueprintAdapter
from core.api_models import ComposePaperRequest
from core.schemas import DifficultyLevel, ExamBlueprint, ExamPaper, MCQuestion, QuestionType


def make_question(
    index: int,
    kp: str,
    difficulty: DifficultyLevel,
    *,
    is_placeholder: bool = False,
) -> MCQuestion:
    return MCQuestion(
        question_id=f"Q-{index:03d}",
        question_type=QuestionType.SINGLE_CHOICE,
        stem=f"第 {index} 题：关于{kp}的说法，正确的是？",
        options={
            "A": f"{kp} 选项 A",
            "B": f"{kp} 选项 B",
            "C": f"{kp} 选项 C",
            "D": f"{kp} 选项 D",
        },
        answer="A",
        knowledge_point=kp,
        difficulty=difficulty,
        analysis="A 正确，B/C/D 错误。",
        is_placeholder=is_placeholder,
    )


def build_blueprint(**overrides) -> ExamBlueprint:
    params = dict(
        exam_title="组卷测试卷",
        total_score=40,
        total_question_count=8,
        question_type_ratio={QuestionType.SINGLE_CHOICE: 1.0},
        knowledge_scope=["队列的定义与操作", "栈的定义与操作", "二叉树遍历", "排序算法比较"],
        difficulty_distribution={
            DifficultyLevel.EASY: 0.25,
            DifficultyLevel.MEDIUM: 0.5,
            DifficultyLevel.HARD: 0.25,
        },
        time_limit=60,
    )
    params.update(overrides)
    return ExamBlueprint(**params)


def build_pool(per_difficulty: int = 4, kps=None) -> list[MCQuestion]:
    kps = kps or ["队列的定义与操作", "栈的定义与操作", "二叉树遍历", "排序算法比较"]
    questions = []
    index = 0
    for difficulty in (
        DifficultyLevel.EASY,
        DifficultyLevel.MEDIUM,
        DifficultyLevel.HARD,
    ):
        for _ in range(per_difficulty):
            for kp in kps:
                index += 1
                questions.append(make_question(index, kp, difficulty))
    return questions


def test_extract_compose_constraints_allocates_exact_counts():
    constraints = BlueprintAdapter.extract_compose_constraints(build_blueprint())
    assert constraints.total_questions == 8
    assert constraints.total_score == 40
    assert sum(constraints.question_type_quotas.values()) == 8
    assert sum(constraints.difficulty_quotas.values()) == 8
    assert constraints.difficulty_quotas[DifficultyLevel.EASY] == 2
    assert constraints.difficulty_quotas[DifficultyLevel.MEDIUM] == 4
    assert constraints.difficulty_quotas[DifficultyLevel.HARD] == 2
    assert constraints.knowledge_scope == [
        "队列的定义与操作",
        "栈的定义与操作",
        "二叉树遍历",
        "排序算法比较",
    ]


def test_allocate_counts_largest_remainder_is_stable():
    counts = BlueprintAdapter.allocate_counts(10, {"A": 1, "B": 1, "C": 1})
    assert sum(counts.values()) == 10
    assert counts["A"] == 4
    assert counts == BlueprintAdapter.allocate_counts(10, {"A": 1, "B": 1, "C": 1})
    assert BlueprintAdapter.allocate_counts(0, {"A": 1}) == {}


def test_extract_constraints_normalizes_kp_ids_and_empty_scope():
    constraints = BlueprintAdapter.extract_compose_constraints(
        build_blueprint(knowledge_scope=["KP-006", "队列"])
    )
    assert constraints.knowledge_scope == ["栈的定义与操作", "队列的定义与操作"]
    empty = BlueprintAdapter.extract_compose_constraints(
        build_blueprint(knowledge_scope=[])
    )
    assert empty.knowledge_scope == []


def test_compose_satisfies_count_and_difficulty_quotas():
    blueprint = build_blueprint()
    result = ComposeAgent().run(
        ComposePaperRequest(question_pool=build_pool(), blueprint=blueprint, seed=7)
    )
    assert result.success is True
    paper = result.data
    assert isinstance(paper, ExamPaper)
    assert paper.total_questions == 8
    assert paper.total_score == 40
    assert paper.paper_id
    difficulty = {}
    for question in paper.questions:
        difficulty[question.difficulty] = difficulty.get(question.difficulty, 0) + 1
    assert difficulty == {
        DifficultyLevel.EASY: 2,
        DifficultyLevel.MEDIUM: 4,
        DifficultyLevel.HARD: 2,
    }
    assert all(q.question_type == QuestionType.SINGLE_CHOICE for q in paper.questions)
    assert set(paper.knowledge_coverage) == set(blueprint.knowledge_scope)
    assert paper.coverage_rate == 1.0


def test_compose_covers_choice_family_from_multiple_choice_blueprint():
    blueprint = build_blueprint(
        question_type_ratio={QuestionType.MULTIPLE_CHOICE: 1.0}
    )
    result = ComposeAgent().run(
        ComposePaperRequest(question_pool=build_pool(), blueprint=blueprint, seed=1)
    )
    assert result.success is True
    assert len(result.data.questions) == 8


def test_compose_seed_makes_selection_reproducible():
    blueprint = build_blueprint()
    pool = build_pool(per_difficulty=5)
    first = ComposeAgent().run(
        ComposePaperRequest(question_pool=pool, blueprint=blueprint, seed=99)
    ).data
    second = ComposeAgent().run(
        ComposePaperRequest(question_pool=pool, blueprint=blueprint, seed=99)
    ).data
    assert [q.question_id for q in first.questions] == [
        q.question_id for q in second.questions
    ]


def test_compose_degrades_gracefully_when_pool_is_small():
    blueprint = build_blueprint()
    pool = build_pool(per_difficulty=1, kps=["队列的定义与操作"])
    result = ComposeAgent().run(
        ComposePaperRequest(question_pool=pool, blueprint=blueprint, seed=3)
    )
    assert result.success is True
    assert result.data.total_questions == len(pool)
    assert result.data.total_questions < blueprint.total_question_count


def test_compose_empty_pool_returns_empty_paper():
    result = ComposeAgent().run(
        ComposePaperRequest(question_pool=[], blueprint=build_blueprint(), seed=0)
    )
    assert result.success is True
    assert result.data.total_questions == 0
    assert result.data.questions == []
    assert result.data.coverage_rate == 0.0


def test_compose_paper_roundtrips_through_exam_paper_schema():
    blueprint = build_blueprint()
    paper = ComposeAgent().run(
        ComposePaperRequest(question_pool=build_pool(), blueprint=blueprint, seed=11)
    ).data
    payload = paper.model_dump(mode="json")
    restored = ExamPaper(**payload)
    assert restored.paper_id == paper.paper_id
    assert restored.total_questions == paper.total_questions
    assert len(restored.questions) == len(paper.questions)


def test_compose_filters_placeholder_questions_and_respects_paper_id():
    blueprint = build_blueprint(total_question_count=2, total_score=4)
    pool = [
        make_question(1, "队列的定义与操作", DifficultyLevel.EASY, is_placeholder=True),
        make_question(2, "栈的定义与操作", DifficultyLevel.EASY),
        make_question(3, "二叉树遍历", DifficultyLevel.MEDIUM),
    ]
    result = ComposeAgent().run(
        ComposePaperRequest(
            question_pool=pool,
            blueprint=blueprint,
            seed=5,
            paper_id="paper-fixed-id",
        )
    )
    assert result.success is True
    assert result.data.paper_id == "paper-fixed-id"
    assert result.data.total_questions == 2
    assert all(not q.is_placeholder for q in result.data.questions)
    assert [q.question_id for q in result.data.questions] == ["Q-002", "Q-003"]
