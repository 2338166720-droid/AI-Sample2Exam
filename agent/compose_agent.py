"""组卷 Agent：按蓝图约束从题目池选题，拼装成完整试卷。

本周为骨架实现，返回模拟试卷；预留约束组卷算法入口。
"""
from datetime import datetime
from typing import Any, List

from agent.base import BaseAgent
from core.api_models import ComposePaperRequest
from core.schemas import DifficultyLevel, ExamPaper
from utils.logger import logger


class ComposeAgent(BaseAgent):
    """组卷 Agent（骨架）。

    输入：ComposePaperRequest（题目池 + 试卷蓝图约束）
    输出：ExamPaper
    """

    agent_name = "compose_agent"
    # 约束组卷为纯内存计算，超时兜底防止异常大题目池卡死
    DEFAULT_TIMEOUT = 30.0

    def _validate_request(self, request_data: Any) -> ComposePaperRequest:
        """入参校验：dict / 模型实例统一转为 ComposePaperRequest。"""
        if isinstance(request_data, ComposePaperRequest):
            return request_data
        if isinstance(request_data, dict):
            return ComposePaperRequest(**request_data)
        raise ValueError(
            f"[{self.agent_name}] 入参类型错误，期望 dict/ComposePaperRequest，"
            f"实际为 {type(request_data).__name__}"
        )

    def _execute(self, req: ComposePaperRequest) -> ExamPaper:
        """模拟组卷逻辑，按蓝图题量截取题目池拼装试卷。

        TODO: 后续接入约束组卷算法（题型/难度/知识点约束），
        替换下方简单的顺序截取。
        """
        blueprint = req.blueprint
        logger.info(
            f"[{self.agent_name}] 接收题目池 {len(req.question_pool)} 道，"
            f"蓝图题量={blueprint.total_question_count}"
        )
        selected = req.question_pool[: blueprint.total_question_count]

        diff_score = {
            DifficultyLevel.EASY: 0.3,
            DifficultyLevel.MEDIUM: 0.6,
            DifficultyLevel.HARD: 0.9,
        }
        average_difficulty = (
            round(
                sum(diff_score.get(q.difficulty, 0.6) for q in selected)
                / len(selected),
                2,
            )
            if selected
            else 0.0
        )

        knowledge_coverage = sorted({q.knowledge_point for q in selected})
        coverage_rate = (
            round(
                min(len(knowledge_coverage) / len(blueprint.knowledge_scope), 1.0),
                2,
            )
            if blueprint.knowledge_scope
            else 0.0
        )

        return ExamPaper(
            paper_id=None,
            paper_title=blueprint.exam_title,
            total_score=blueprint.total_score,
            total_questions=len(selected),
            average_difficulty=average_difficulty,
            questions=selected,
            knowledge_coverage=knowledge_coverage,
            coverage_rate=coverage_rate,
            generate_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
