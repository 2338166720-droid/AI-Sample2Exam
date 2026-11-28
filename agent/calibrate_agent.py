"""校准 Agent：通过模拟学生作答 + IRT 估算题目难度与区分度参数。

本周为骨架实现，返回模拟参数；预留 IRT 与模拟学生作答入口。
"""
from typing import Any, List

from agent.base import BaseAgent
from core.api_models import CalibrateDifficultyRequest
from core.schemas import DifficultyLevel, DifficultyParams
from utils.logger import logger


class CalibrateAgent(BaseAgent):
    """校准 Agent（骨架）。

    输入：CalibrateDifficultyRequest（题目列表 + 校准方法）
    输出：list[DifficultyParams]
    """

    agent_name = "calibrate_agent"

    def _validate_request(self, request_data: Any) -> CalibrateDifficultyRequest:
        """入参校验：dict / 模型实例统一转为 CalibrateDifficultyRequest。"""
        if isinstance(request_data, CalibrateDifficultyRequest):
            return request_data
        if isinstance(request_data, dict):
            return CalibrateDifficultyRequest(**request_data)
        raise ValueError(
            f"[{self.agent_name}] 入参类型错误，期望 dict/CalibrateDifficultyRequest，"
            f"实际为 {type(request_data).__name__}"
        )

    def _execute(self, req: CalibrateDifficultyRequest) -> List[DifficultyParams]:
        """模拟校准逻辑，返回每道题的难度参数。

        TODO: 后续接入 IRT 与模拟学生作答，替换下方按难度标签的简单映射。
        """
        logger.info(
            f"[{self.agent_name}] 接收待校准题目 {len(req.questions)} 道，"
            f"方法={req.method}"
        )
        diff_map = {
            DifficultyLevel.EASY: -1.0,
            DifficultyLevel.MEDIUM: 0.0,
            DifficultyLevel.HARD: 1.0,
        }
        params: List[DifficultyParams] = []
        for i, q in enumerate(req.questions):
            params.append(
                DifficultyParams(
                    question_id=q.question_id or f"Q{i + 1}",
                    difficulty_value=diff_map.get(q.difficulty, 0.0),
                    discrimination=1.0,
                    guess_prob=0.25,
                    predict_accuracy=0.75,
                    calibrate_method=req.method,
                )
            )
        return params
