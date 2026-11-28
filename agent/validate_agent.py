"""验证 Agent：前置过滤明显不合格的题目，输出验证报告。

复用 core.validator.QuestionValidator 的公共校验能力，覆盖最常见的生成问题：
字段缺失、答案错误、选项重复 / 冲突，输出统一 ValidationReport。
"""
from datetime import datetime
from typing import Any

from agent.base import BaseAgent
from core.api_models import ValidateQuestionRequest
from core.schemas import ValidationReport
from core.validator import QuestionValidator
from utils.logger import logger


class ValidateAgent(BaseAgent):
    """验证 Agent。

    输入：ValidateQuestionRequest（内含单道 MCQuestion）
    输出：ValidationReport

    本周落地的基础校验（四标志统一语义：True=通过/合格）：
    - schema_valid        结构合规（Pydantic：字段完整 / 类型合法）
    - answer_unique       答案唯一（答案在选项 key 中且内容唯一）
    - semantic_duplicate  预留位，默认通过（题目级语义重复检测，后续升级为向量相似度）
    - knowledge_match     预留位，默认通过（知识点匹配度，后续增强）

    置信度规则：初始 1.0，每失败一项扣 0.2，限制在 0~1。
    """

    agent_name = "validate_agent"

    def _validate_request(self, request_data: Any) -> ValidateQuestionRequest:
        """入参校验：dict / 模型实例统一转为 ValidateQuestionRequest。"""
        if isinstance(request_data, ValidateQuestionRequest):
            return request_data
        if isinstance(request_data, dict):
            return ValidateQuestionRequest(**request_data)
        raise ValueError(
            f"[{self.agent_name}] 入参类型错误，期望 dict/ValidateQuestionRequest，"
            f"实际为 {type(request_data).__name__}"
        )

    def _execute(self, req: ValidateQuestionRequest) -> ValidationReport:
        question = req.question
        fail_reasons = []

        # 1. Schema 基础校验（字段完整性、类型合法性）
        schema_valid, schema_msg = QuestionValidator.schema_validate(question)
        if not schema_valid:
            fail_reasons.append(schema_msg)

        # 2. 业务规则校验（题干长度、答案合法、选项去重、知识点非空）
        _, business_errors = QuestionValidator.business_validate(question)
        fail_reasons.extend(business_errors)

        # 3. 答案唯一性（答案在选项 key 中且该选项内容唯一）
        answer_unique = QuestionValidator.check_answer(question) == ""

        # 4. 选项冲突校验（语义包含关系，基础版）
        conflict_reason = QuestionValidator.check_option_conflict(question)
        if conflict_reason:
            fail_reasons.append(conflict_reason)

        # 5. 产品级补充规则：例题必须带答案解析（错因诊断依赖）
        if not question.analysis or not question.analysis.strip():
            fail_reasons.append("缺少答案解析")

        # 6. 计算整体置信度：初始 1.0，每失败一项扣 0.2，限制 0~1
        confidence = max(0.0, min(1.0, 1.0 - len(fail_reasons) * 0.2))
        confidence = round(confidence, 2)

        is_valid = len(fail_reasons) == 0

        logger.info(
            f"[{self.agent_name}] 验证完成：题目={question.question_id or 'temp'}，"
            f"通过={is_valid}，置信度={confidence}，失败原因数={len(fail_reasons)}"
        )

        return ValidationReport(
            question_id=question.question_id or "temp",
            is_valid=is_valid,
            schema_valid=schema_valid,
            answer_unique=answer_unique,
            semantic_duplicate=True,   # 预留位：题目级语义重复检测未实现，默认视为「通过」（后续升级为向量相似度）
            knowledge_match=True,      # 预留位：知识点匹配度未实现，默认视为「通过」（后续增强）
            fail_reasons=fail_reasons,
            confidence_score=confidence,
            validate_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
