"""解析 Agent：读取样例卷文本，提取试卷结构，输出标准化试卷蓝图。

本周为骨架实现，返回模拟蓝图；预留对接胡金燕解析能力的入口，
后续将样例卷文本接入真实解析逻辑，替换模拟返回。
"""
from typing import Any

from agent.base import BaseAgent
from core.api_models import ParseExamRequest
from core.schemas import DifficultyLevel, ExamBlueprint, QuestionType
from utils.logger import logger


class ParseAgent(BaseAgent):
    """解析 Agent（骨架）。

    输入：样例卷文本（推荐直接传字符串，用户体验优先；也支持 dict / ParseExamRequest）
    输出：ExamBlueprint 试卷蓝图
    """

    agent_name = "parse_agent"
    # 未来接入真实 LLM 解析，按“单次超时 60s × 最多 3 次重试”预留兜底
    DEFAULT_TIMEOUT = 200.0

    def _validate_request(self, request_data: Any) -> ParseExamRequest:
        """入参校验：字符串 / dict / 模型实例统一转为 ParseExamRequest。"""
        if isinstance(request_data, ParseExamRequest):
            return request_data
        if isinstance(request_data, str):
            return ParseExamRequest(exam_text=request_data)
        if isinstance(request_data, dict):
            return ParseExamRequest(**request_data)
        raise ValueError(
            f"[{self.agent_name}] 入参类型错误，期望 str/dict/ParseExamRequest，"
            f"实际为 {type(request_data).__name__}"
        )

    def _execute(self, req: ParseExamRequest) -> ExamBlueprint:
        """解析样例卷文本，返回模拟试卷蓝图。

        TODO: 对接胡金燕解析能力，从 exam_text 提取真实的题型比例、
        难度分布、知识点范围，替换下方模拟数据。
        """
        logger.info(
            f"[{self.agent_name}] 接收样例卷：学科={req.subject}，"
            f"文本长度={len(req.exam_text)}"
        )
        blueprint = ExamBlueprint(
            exam_title=f"{req.subject}模拟试卷",
            total_score=100,
            total_question_count=10,
            question_type_ratio={
                QuestionType.MULTIPLE_CHOICE: 0.7,
                QuestionType.PROGRAMMING: 0.3,
            },
            knowledge_scope=["栈", "队列", "二叉树"],
            difficulty_distribution={
                DifficultyLevel.EASY: 0.3,
                DifficultyLevel.MEDIUM: 0.5,
                DifficultyLevel.HARD: 0.2,
            },
            time_limit=120,
        )
        return blueprint
