"""IRT 难度校准器（2PL 模型最小可用版）。

基于模拟作答矩阵估算每题的难度（b）与区分度（a）参数：
- 优先调用 girth 库的 twopl_mml（2PL 边际极大似然估计）。
  （原计划用 pyirt，但 pyirt 的 C 扩展在 Python 3.12/MSVC 下无法编译，第二周已替换为 girth）
- girth 不可用或估计失败时，回退到自研简化矩估计法兜底，保证模块不失效。

输出严格对齐 core.schemas.DifficultyParams，不增删字段。
"""
from typing import List

import numpy as np

from core.schemas import DifficultyLevel, DifficultyParams
from utils.logger import logger


class IRTCalibrator:
    """IRT 难度校准器（类方法形式，无需实例化）。"""

    # 难度 → 等级的阈值（b 约 -3~3，对齐 easy=-1 / medium=0 / hard=1）
    LEVEL_EASY_THRESHOLD = -0.5
    LEVEL_HARD_THRESHOLD = 0.5
    # 钳制范围（对齐 DifficultyParams 字段约束）
    DIFFICULTY_MIN = -3.0
    DIFFICULTY_MAX = 3.0
    DISCRIMINATION_MIN = 0.0
    DISCRIMINATION_MAX = 2.0
    GUESS_PROB = 0.25  # 四选一选择题猜测概率

    @classmethod
    def calibrate(cls, response_matrix, question_ids) -> List[DifficultyParams]:
        """基于作答矩阵估算每题 IRT 参数。

        :param response_matrix: 作答矩阵，行=学生、列=题目，值 1=答对 / 0=答错
        :param question_ids: 题目 ID 列表，与矩阵列一一对应
        :return: 每题 DifficultyParams（难度 b、区分度 a、预测正确率等）
        """
        cls._validate(response_matrix, question_ids)
        try:
            return cls._calibrate_girth(response_matrix, question_ids)
        except Exception as exc:
            logger.warning(f"[irt_calibrator] girth 2PL 估计失败，回退自研 2PL: {exc}")
            return cls.calibrate_2pl(response_matrix, question_ids)

    @classmethod
    def difficulty_to_level(cls, difficulty_value: float) -> DifficultyLevel:
        """将连续难度值 b 映射为 easy/medium/hard 三级。"""
        if difficulty_value < cls.LEVEL_EASY_THRESHOLD:
            return DifficultyLevel.EASY
        if difficulty_value > cls.LEVEL_HARD_THRESHOLD:
            return DifficultyLevel.HARD
        return DifficultyLevel.MEDIUM

    @classmethod
    def normalize_difficulty(cls, difficulty_value: float) -> float:
        """将 IRT 难度 b（约 -3~3）归一化到 0~1（0=最容易，1=最难）。"""
        normalized = (difficulty_value - cls.DIFFICULTY_MIN) / (
            cls.DIFFICULTY_MAX - cls.DIFFICULTY_MIN
        )
        return round(max(0.0, min(1.0, normalized)), 4)

    @classmethod
    def calibrate_2pl(
        cls, response_matrix, question_ids, max_iter: int = 30, tol: float = 1e-3
    ) -> List[DifficultyParams]:
        """自研 2PL 参数估计：矩估计初始化 + 牛顿迭代微调 + 异常过滤。

        稳定性优先：全对/全错题目自动降级为极端难度；迭代不收敛保留矩估计结果，绝不报错。

        :param response_matrix: 作答矩阵，行=学生、列=题目，值 1=答对 / 0=答错
        :param question_ids: 题目 ID 列表
        :param max_iter: 牛顿迭代最大次数
        :param tol: 收敛阈值
        """
        cls._validate(response_matrix, question_ids)
        matrix = np.asarray(response_matrix, dtype=float)
        n_people, n_items = matrix.shape
        col_means = matrix.mean(axis=0)

        # 学生能力代理：标准化总分
        total = matrix.sum(axis=1)
        theta = (total - total.mean()) / (total.std() + 1e-9)

        # 异常值过滤：全对/全错列
        extreme = (col_means <= 0.0) | (col_means >= 1.0)

        # 矩估计初始化：b = -logit(p)，p 钳制避免极端
        p = np.clip(col_means, 0.02, 0.98)
        b = -np.log(p / (1.0 - p))

        # 牛顿迭代微调 b（1PL 一维牛顿，固定 theta）
        converged = True
        for _ in range(max_iter):
            max_delta = 0.0
            for j in range(n_items):
                if extreme[j]:
                    continue
                prob = cls._sigmoid(theta - b[j])
                f = prob.mean() - col_means[j]
                fp = -(prob * (1.0 - prob)).mean()
                if abs(fp) < 1e-12:
                    continue
                step = f / fp
                b[j] -= step
                max_delta = max(max_delta, abs(step))
            if max_delta < tol:
                break
        else:
            converged = False

        # 区分度 a：点二列相关（题目-剩余总分），缩放并钳制 [0,2]
        a = np.zeros(n_items)
        for j in range(n_items):
            if extreme[j]:
                continue
            item = matrix[:, j]
            rest = total - item
            if np.std(item) > 0 and np.std(rest) > 0:
                r = float(np.corrcoef(item, rest)[0, 1])
                a[j] = max(0.0, min(2.0, 2.0 * r))

        # 极端题目降级：全对→最容易，全错→最难，区分度 0
        for j in range(n_items):
            if col_means[j] >= 1.0:
                b[j] = cls.DIFFICULTY_MIN
                a[j] = 0.0
            elif col_means[j] <= 0.0:
                b[j] = cls.DIFFICULTY_MAX
                a[j] = 0.0

        method = "self_2pl" if converged else "self_2pl_not_converged"
        return cls._build_params(question_ids, matrix, b, a, theta, method)

    # ---------- 内部实现 ----------
    @staticmethod
    def _validate(response_matrix, question_ids) -> None:
        if not question_ids:
            raise ValueError("question_ids 不能为空")
        if len(response_matrix) == 0:
            raise ValueError("response_matrix 不能为空")
        n_questions = len(question_ids)
        for i, row in enumerate(response_matrix):
            if len(row) != n_questions:
                raise ValueError(f"第 {i} 行作答长度 {len(row)} 与题目数 {n_questions} 不一致")

    @classmethod
    def _calibrate_girth(cls, response_matrix, question_ids) -> List[DifficultyParams]:
        from girth import twopl_mml

        matrix = np.asarray(response_matrix, dtype=int)  # [people, items]
        items_x_people = matrix.T  # girth 期望 [items, participants]
        result = twopl_mml(items_x_people)
        difficulty = np.asarray(result["Difficulty"], dtype=float)
        discrimination = np.asarray(result["Discrimination"], dtype=float)
        ability = np.asarray(result.get("Ability", np.zeros(matrix.shape[0])), dtype=float)
        if np.isnan(difficulty).any() or np.isnan(discrimination).any():
            raise ValueError("girth 估计结果含 NaN")
        return cls._build_params(
            question_ids, matrix, difficulty, discrimination, ability, "girth_2pl"
        )

    @classmethod
    def _calibrate_fallback(cls, response_matrix, question_ids) -> List[DifficultyParams]:
        matrix = np.asarray(response_matrix, dtype=float)  # [people, items]
        # 难度：由观测正确率反解（1PL 矩估计，b = -logit(p)）
        p = np.clip(matrix.mean(axis=0), 0.05, 0.95)
        difficulty = -np.log(p / (1.0 - p))
        # 区分度：简化版固定 1.0（矩估计法不估计区分度，仅保证链路可跑通）
        discrimination = np.ones(len(question_ids))
        # 能力代理：标准化总分
        total = matrix.sum(axis=1)
        ability = (total - total.mean()) / (total.std() + 1e-9)
        return cls._build_params(
            question_ids, matrix, difficulty, discrimination, ability, "moment_estimation_2pl"
        )

    @classmethod
    def _build_params(
        cls, question_ids, matrix, difficulty, discrimination, ability, method
    ) -> List[DifficultyParams]:
        params: List[DifficultyParams] = []
        for j, qid in enumerate(question_ids):
            b = float(np.clip(difficulty[j], cls.DIFFICULTY_MIN, cls.DIFFICULTY_MAX))
            a = float(np.clip(discrimination[j], cls.DISCRIMINATION_MIN, cls.DISCRIMINATION_MAX))
            # 预测正确率：模型对该题作答的预测准确率
            pred_prob = cls._sigmoid(a * (ability - b))
            pred = (pred_prob >= 0.5).astype(int)
            actual = matrix[:, j].astype(int)
            accuracy = float((pred == actual).mean()) if len(actual) else 0.0
            params.append(
                DifficultyParams(
                    question_id=qid,
                    difficulty_value=round(b, 4),
                    discrimination=round(a, 4),
                    guess_prob=cls.GUESS_PROB,
                    predict_accuracy=round(accuracy, 4),
                    calibrate_method=method,
                    calibration_status="completed",
                )
            )
        return params

    @staticmethod
    def _sigmoid(x):
        """逻辑斯蒂函数（支持标量或数组，防溢出）。"""
        x = np.clip(x, -30.0, 30.0)
        return 1.0 / (1.0 + np.exp(-x))
