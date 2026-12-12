"""第三周步骤3：分层模拟学生作答引擎 单元测试。

覆盖能力层级区分度、难度负相关、批量作答矩阵格式与统计性质、样本量可配置。
"""
from __future__ import annotations

import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from core.schemas import DifficultyLevel
from core.simulated_student import SimulatedStudent


def test_base_correct_rate_at_medium_difficulty():
    assert SimulatedStudent("low").correct_probability(DifficultyLevel.MEDIUM) == pytest.approx(0.3)
    assert SimulatedStudent("medium").correct_probability(DifficultyLevel.MEDIUM) == pytest.approx(0.65)
    assert SimulatedStudent("high").correct_probability(DifficultyLevel.MEDIUM) == pytest.approx(0.9)


def test_ability_differentiation():
    low = SimulatedStudent("low")
    medium = SimulatedStudent("medium")
    high = SimulatedStudent("high")
    for diff in DifficultyLevel:
        p_low = low.correct_probability(diff)
        p_med = medium.correct_probability(diff)
        p_high = high.correct_probability(diff)
        assert p_low < p_med < p_high


def test_difficulty_negative_correlation():
    for level in ("low", "medium", "high"):
        student = SimulatedStudent(level)
        assert (
            student.correct_probability(DifficultyLevel.EASY)
            > student.correct_probability(DifficultyLevel.MEDIUM)
            > student.correct_probability(DifficultyLevel.HARD)
        )


def test_answer_question_returns_bool():
    student = SimulatedStudent("medium")
    assert isinstance(student.answer_question(DifficultyLevel.MEDIUM), bool)


def test_batch_simulate_matrix_shape_and_values():
    difficulties = [DifficultyLevel.EASY, DifficultyLevel.MEDIUM, DifficultyLevel.HARD]
    matrix = SimulatedStudent.batch_simulate(difficulties, sample_per_question=200)
    assert len(matrix) == 200
    assert all(len(row) == 3 for row in matrix)
    assert all(value in (0, 1) for row in matrix for value in row)


def test_batch_simulate_configurable_sample_size():
    matrix = SimulatedStudent.batch_simulate([DifficultyLevel.MEDIUM], sample_per_question=50)
    assert len(matrix) == 50
    assert all(len(row) == 1 for row in matrix)


def test_batch_simulate_accuracy_differentiation():
    # 全低能力 vs 全高能力，同样中等难度题，整体正确率应有明显区分
    difficulties = [DifficultyLevel.MEDIUM] * 10
    low_matrix = SimulatedStudent.batch_simulate(
        difficulties, sample_per_question=200, ability_mix={"low": 1.0}
    )
    high_matrix = SimulatedStudent.batch_simulate(
        difficulties, sample_per_question=200, ability_mix={"high": 1.0}
    )
    low_avg = sum(sum(row) for row in low_matrix) / (200 * 10)
    high_avg = sum(sum(row) for row in high_matrix) / (200 * 10)
    assert low_avg < 0.45
    assert high_avg > 0.75
    assert low_avg < high_avg


def test_invalid_ability_level_raises():
    with pytest.raises(ValueError):
        SimulatedStudent("expert")
    with pytest.raises(ValueError):
        SimulatedStudent.batch_simulate(
            [DifficultyLevel.MEDIUM], ability_mix={"expert": 1.0}
        )


def test_five_ability_levels():
    levels = ["very_low", "low", "medium", "high", "very_high"]
    rates = [SimulatedStudent(level).base_correct_rate for level in levels]
    # 5 档正确率严格递增，区分度显著
    assert rates == sorted(rates)
    assert SimulatedStudent("very_low").base_correct_rate < 0.3
    assert SimulatedStudent("very_high").base_correct_rate > 0.9


def test_irt_2pl_answer_model():
    student = SimulatedStudent("medium")
    b = 0.0
    p_high_a = student.correct_probability_irt(b, discrimination_a=2.0)
    p_low_a = student.correct_probability_irt(b, discrimination_a=0.5)
    # 高区分度放大能力差异，θ>0、b=0 时 P>0.5
    assert p_high_a > 0.5
    assert p_high_a > p_low_a
    assert isinstance(student.answer_question_irt(0.0, 1.0), bool)


def test_batch_simulate_fixed_seed_reproducible():
    difficulties = [DifficultyLevel.EASY, DifficultyLevel.MEDIUM, DifficultyLevel.HARD]
    m1 = SimulatedStudent.batch_simulate(difficulties, sample_per_question=100, seed=42)
    m2 = SimulatedStudent.batch_simulate(difficulties, sample_per_question=100, seed=42)
    assert m1 == m2
