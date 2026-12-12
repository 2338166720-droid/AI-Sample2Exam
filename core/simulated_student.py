"""分层模拟学生作答引擎（5 档能力）。

第四周升级：能力层级从 3 档扩展到 5 档（very_low / low / medium / high / very_high），
作答概率采用标准 IRT 2PL 逻辑斯蒂模型 P(答对) = sigmoid(a·(θ - b))，而非简单线性折扣；
支持固定随机种子保证实验可复现。

模型说明：
- θ：能力参数，由基础正确率反解（logit）得到，保证中等难度下正确率=基础正确率；
- b：题目难度参数（越难 b 越大）；
- a：区分度参数（越大区分能力越强，默认 1.0 退化为 1PL）。
"""
import math
import random
from typing import Dict, List, Optional

from core.schemas import DifficultyLevel


class SimulatedStudent:
    """模拟学生作答引擎。"""

    # 5 档能力层级 → 基础正确率（中等难度下正确率锚点）
    BASE_CORRECT_RATE: Dict[str, float] = {
        "very_low": 0.15,
        "low": 0.3,
        "medium": 0.65,
        "high": 0.9,
        "very_high": 0.97,
    }
    # 难度 → 难度参数 b（IRT：b 越大越难）
    DIFFICULTY_B: Dict[DifficultyLevel, float] = {
        DifficultyLevel.EASY: -1.0,
        DifficultyLevel.MEDIUM: 0.0,
        DifficultyLevel.HARD: 1.0,
    }
    # 批量模拟默认能力层级混合比例（5 档近似正态分布）
    DEFAULT_ABILITY_MIX: Dict[str, float] = {
        "very_low": 0.1,
        "low": 0.25,
        "medium": 0.3,
        "high": 0.25,
        "very_high": 0.1,
    }

    def __init__(self, ability_level: str = "medium"):
        if ability_level not in self.BASE_CORRECT_RATE:
            raise ValueError(
                f"非法能力层级 {ability_level!r}，仅支持 {sorted(self.BASE_CORRECT_RATE)}"
            )
        self.ability_level = ability_level
        self.base_correct_rate = self.BASE_CORRECT_RATE[ability_level]
        # 能力参数 θ：由基础正确率反解（logit），中等难度下正确率恰为基础正确率
        self.theta = self._logit(self.base_correct_rate)

    def correct_probability(self, difficulty: DifficultyLevel) -> float:
        """返回某难度下的作答正确率（1PL：a=1，确定性，不随机抽样）。"""
        b = self.DIFFICULTY_B.get(difficulty, self.DIFFICULTY_B[DifficultyLevel.MEDIUM])
        return self._sigmoid(self.theta - b)

    def correct_probability_irt(self, difficulty_b: float, discrimination_a: float = 1.0) -> float:
        """IRT 2PL 正确率：P(答对) = sigmoid(a·(θ - b))（确定性）。"""
        return self._sigmoid(discrimination_a * (self.theta - difficulty_b))

    def answer_question(self, difficulty: DifficultyLevel) -> bool:
        """单题作答（1PL）：按正确率随机抽样，返回是否答对。"""
        return self._answer(difficulty, random)

    def answer_question_irt(self, difficulty_b: float, discrimination_a: float = 1.0) -> bool:
        """基于 IRT 2PL 模型作答：P = sigmoid(a·(θ - b))，随机抽样。"""
        p = self.correct_probability_irt(difficulty_b, discrimination_a)
        return random.random() < p

    def _answer(self, difficulty: DifficultyLevel, rng) -> bool:
        """内部作答（可注入随机源，用于固定种子复现）。"""
        p = self.correct_probability(difficulty)
        return rng.random() < p

    @classmethod
    def batch_simulate(
        cls,
        question_difficulties: List[DifficultyLevel],
        sample_per_question: int = 200,
        ability_mix: Optional[Dict[str, float]] = None,
        seed: Optional[int] = None,
    ) -> List[List[int]]:
        """批量生成作答矩阵。

        :param question_difficulties: 每道题的难度列表（矩阵列）
        :param sample_per_question: 每道题的作答样本数（=学生数，即矩阵行数）
        :param ability_mix: 能力层级混合比例，如 {"low":0.3,"medium":0.5,"high":0.2}
        :param seed: 随机种子（固定后结果可复现）
        :return: 作答矩阵，行=学生样本，列=题目，值 1=答对 / 0=答错
        """
        if sample_per_question <= 0:
            raise ValueError("sample_per_question 必须 > 0")

        mix = ability_mix or cls.DEFAULT_ABILITY_MIX
        invalid = [lvl for lvl in mix if lvl not in cls.BASE_CORRECT_RATE]
        if invalid:
            raise ValueError(f"非法能力层级 {invalid}，仅支持 {sorted(cls.BASE_CORRECT_RATE)}")

        levels = list(mix.keys())
        weights = [max(0.0, mix[lvl]) for lvl in levels]
        if sum(weights) <= 0:
            raise ValueError("ability_mix 权重之和必须 > 0")

        # 固定种子：使用独立随机源，保证实验可复现
        rng = random.Random(seed) if seed is not None else random
        abilities = rng.choices(levels, weights=weights, k=sample_per_question)

        # 每个层级只实例化一次并复用（性能可控）
        students = {level: cls(level) for level in cls.BASE_CORRECT_RATE}
        matrix: List[List[int]] = []
        for ability in abilities:
            student = students[ability]
            row = [1 if student._answer(d, rng) else 0 for d in question_difficulties]
            matrix.append(row)
        return matrix

    @staticmethod
    def _sigmoid(x: float) -> float:
        """逻辑斯蒂函数。"""
        return 1.0 / (1.0 + math.exp(-x))

    @staticmethod
    def _logit(p: float) -> float:
        """逻辑斯蒂反函数（概率 → 对数几率），夹在 (0,1) 内避免 log 越界。"""
        p = max(1e-6, min(1.0 - 1e-6, p))
        return math.log(p / (1.0 - p))
