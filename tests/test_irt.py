"""第三周步骤4：IRT 难度校准雏形 单元测试。

覆盖校准输出（难度/区分度）、难度→等级映射、0~1 归一化、girth 失败回退、
以及 CalibrateAgent 集成（模拟作答 + 校准）。
"""
from __future__ import annotations

import os
import random
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.calibrate_agent import CalibrateAgent
from core.api_models import CalibrateDifficultyRequest
from core.irt_calibrator import IRTCalibrator
from core.schemas import DifficultyLevel, MCQuestion
from core.simulated_student import SimulatedStudent


def make_mc(difficulty: DifficultyLevel, idx: int) -> MCQuestion:
    return MCQuestion(
        question_id=f"Q{idx}",
        stem=f"关于知识点{idx}的测试题（难度 {difficulty.value}）",
        options={"A": "选项A", "B": "选项B", "C": "选项C", "D": "选项D"},
        answer="A",
        knowledge_point="栈的定义与操作",
        difficulty=difficulty,
        analysis="测试解析",
    )


def test_calibrate_outputs_monotonic_difficulty():
    random.seed(42)
    difficulties = [DifficultyLevel.EASY, DifficultyLevel.MEDIUM, DifficultyLevel.HARD]
    matrix = SimulatedStudent.batch_simulate(difficulties, sample_per_question=300)
    params = IRTCalibrator.calibrate(matrix, ["easy", "medium", "hard"])

    assert len(params) == 3
    # 简单题难度值低、难题难度值高（符合直觉分布）
    assert params[0].difficulty_value < params[1].difficulty_value < params[2].difficulty_value
    for p in params:
        assert -3.0 <= p.difficulty_value <= 3.0
        assert 0.0 <= p.discrimination <= 2.0
        assert 0.0 <= p.predict_accuracy <= 1.0


def test_difficulty_to_level():
    assert IRTCalibrator.difficulty_to_level(-1.0) == DifficultyLevel.EASY
    assert IRTCalibrator.difficulty_to_level(0.0) == DifficultyLevel.MEDIUM
    assert IRTCalibrator.difficulty_to_level(1.0) == DifficultyLevel.HARD
    assert IRTCalibrator.difficulty_to_level(-0.6) == DifficultyLevel.EASY
    assert IRTCalibrator.difficulty_to_level(0.6) == DifficultyLevel.HARD


def test_normalize_difficulty():
    assert IRTCalibrator.normalize_difficulty(-3.0) == 0.0
    assert IRTCalibrator.normalize_difficulty(0.0) == 0.5
    assert IRTCalibrator.normalize_difficulty(3.0) == 1.0


def test_calibrate_fallback_when_girth_unavailable(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("girth unavailable")

    monkeypatch.setattr(IRTCalibrator, "_calibrate_girth", classmethod(boom))

    random.seed(7)
    matrix = SimulatedStudent.batch_simulate(
        [DifficultyLevel.EASY, DifficultyLevel.HARD], sample_per_question=200
    )
    params = IRTCalibrator.calibrate(matrix, ["easy", "hard"])

    assert len(params) == 2
    assert all(p.calibrate_method in ("self_2pl", "self_2pl_not_converged") for p in params)
    # 兜底路径同样满足：简单题难度低、难题难度高
    assert params[0].difficulty_value < params[1].difficulty_value


def test_calibrate_2pl_self_developed():
    random.seed(7)
    matrix = SimulatedStudent.batch_simulate(
        [DifficultyLevel.EASY, DifficultyLevel.MEDIUM, DifficultyLevel.HARD],
        sample_per_question=300,
    )
    params = IRTCalibrator.calibrate_2pl(matrix, ["easy", "medium", "hard"])
    assert len(params) == 3
    assert params[0].difficulty_value < params[1].difficulty_value < params[2].difficulty_value
    assert all(p.calibrate_method.startswith("self_2pl") for p in params)
    for p in params:
        assert -3.0 <= p.difficulty_value <= 3.0
        assert 0.0 <= p.discrimination <= 2.0


def test_calibrate_2pl_extreme_input_no_error():
    # 全对 + 全错题目不报错，自动降级为极端难度
    matrix = [
        [1, 1, 0, 0],  # 学生1
        [1, 1, 0, 0],  # 学生2
        [1, 1, 0, 0],  # 学生3
    ]
    # 列0、1全对，列2、3全错
    params = IRTCalibrator.calibrate_2pl(matrix, ["all_correct", "all_correct2", "all_wrong", "all_wrong2"])
    assert len(params) == 4
    # 全对 → 最容易（b 最低），全错 → 最难（b 最高）
    assert params[0].difficulty_value <= params[2].difficulty_value


def test_calibrate_agent_integration():
    random.seed(11)
    questions = [
        make_mc(DifficultyLevel.EASY, 1),
        make_mc(DifficultyLevel.MEDIUM, 2),
        make_mc(DifficultyLevel.HARD, 3),
    ]
    resp = CalibrateAgent().run(CalibrateDifficultyRequest(questions=questions))

    assert resp.success is True
    params = resp.data
    assert len(params) == 3
    assert [p.question_id for p in params] == ["Q1", "Q2", "Q3"]
    assert params[0].difficulty_value < params[1].difficulty_value < params[2].difficulty_value


def test_calibrate_invalid_input_raises():
    import pytest

    with pytest.raises(ValueError):
        IRTCalibrator.calibrate([], [])
    with pytest.raises(ValueError):
        IRTCalibrator.calibrate([[1, 0, 1]], ["q1", "q2"])  # 列数不一致
