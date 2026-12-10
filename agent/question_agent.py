"""出题 Agent：按蓝图约束、知识点、误解标签生成标准化选择题。

本周为骨架实现，返回模拟题目；预留 LLM 调用位，后续接入真实生成逻辑。
"""
from typing import Any, List

from agent.base import BaseAgent
from core.api_models import GenerateQuestionRequest
from core.schemas import MCQuestion
from utils.logger import logger


class QuestionAgent(BaseAgent):
    """出题 Agent（骨架）。

    输入：GenerateQuestionRequest
    输出：list[MCQuestion]
    """

    agent_name = "question_agent"
    # 未来接入真实 LLM 生成，按“单次超时 60s × 最多 3 次重试”预留兜底
    DEFAULT_TIMEOUT = 200.0

    def _validate_request(self, request_data: Any) -> GenerateQuestionRequest:
        """入参校验：dict / 模型实例统一转为 GenerateQuestionRequest。"""
        if isinstance(request_data, GenerateQuestionRequest):
            return request_data
        if isinstance(request_data, dict):
            return GenerateQuestionRequest(**request_data)
        raise ValueError(
            f"[{self.agent_name}] 入参类型错误，期望 dict/GenerateQuestionRequest，"
            f"实际为 {type(request_data).__name__}"
        )

    def _execute(self, req: GenerateQuestionRequest) -> List[MCQuestion]:
        """核心出题逻辑（本周先搭框架，后续填充完整 LLM 生成逻辑）。

        规划能力：
        1. 接收蓝图约束、知识点、误解标签
        2. 调用 LLM 生成指定数量的标准化选择题
        3. 输出 MCQuestion 结构的题目列表
        """
        logger.info(
            f"[{self.agent_name}] 接收参数：知识点={req.knowledge_points}，"
            f"题型={req.question_type}，难度={req.difficulty}，数量={req.count}"
        )
        # TODO: 后续填充真实生成逻辑，替换下方模拟数据。
        #  预留 LLM 调用位（依赖与 config 已就绪，接入时取消注释即可）：
        #   from utils.llm_client import llm_client
        #   resp = llm_client.call(prompt=..., system_prompt=..., json_mode=True)

        # 知识点兜底：直接调用接口时可能传空列表，避免除零；适配层正常链路保证非空。
        knowledge_points = req.knowledge_points or ["默认知识点"]
        questions: List[MCQuestion] = []
        for i in range(req.count):
            knowledge_point = knowledge_points[i % len(knowledge_points)]
            questions.append(
                MCQuestion(
                    question_id=f"mock_{i + 1:03d}",
                    question_type=req.question_type,
                    stem=f"关于「{knowledge_point}」的第{i + 1}道模拟选择题",
                    options={
                        "A": f"选项A：{knowledge_point}相关描述",
                        "B": f"选项B：{knowledge_point}相关描述",
                        "C": f"选项C：{knowledge_point}相关描述",
                        "D": f"选项D：{knowledge_point}相关描述",
                    },
                    answer="A",
                    knowledge_point=knowledge_point,
                    difficulty=req.difficulty,
                    misconception_tag=(
                        req.misconception_tags[0] if req.misconception_tags else None
                    ),
                    analysis=f"本题考察{knowledge_point}，正确答案为A。",
                )
            )
        logger.info(f"[{self.agent_name}] 生成模拟题目 {len(questions)} 道")
        return questions
