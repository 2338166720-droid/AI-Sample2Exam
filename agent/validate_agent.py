"""验证 Agent：多维度自动验证，输出统一验证报告。

第三周升级：在第二周基础校验之上，落地 4 维度全量校验（Schema / 答案一致性 /
知识点命中 / 语义查重）+ 选项冲突检测，支持按失败类型分类统计，低置信度题目
进入人工审核队列（下游消费 confidence_score 与 fail_categories）。
"""
from datetime import datetime
from typing import Any, Dict, List

from agent.base import BaseAgent
from core.api_models import ValidateQuestionRequest
from core.schemas import ValidationReport
from core.validator import QuestionValidator
from utils.logger import logger


class ValidateAgent(BaseAgent):
    """验证 Agent。

    输入：ValidateQuestionRequest（单道 MCQuestion + 可选 question_pool）
    输出：ValidationReport

    四标志统一语义（True=通过/合格）：
    - schema_valid        结构合规（Pydantic + 题干长度）
    - answer_unique       答案唯一（答案在选项 key 中且内容唯一）
    - knowledge_match     知识点命中（声明知识点在胡金燕锁定词表内）
    - semantic_duplicate  无语义重复（与题库相似度低于阈值）

    置信度规则：初始 1.0，每失败一个维度扣 0.2，限制在 0~1。
    """

    agent_name = "validate_agent"

    # 失败分类键（供 fail_categories 统计与日志使用）
    CATEGORY_SCHEMA = "schema"
    CATEGORY_ANSWER = "answer_consistency"
    CATEGORY_OPTION = "option_conflict"
    CATEGORY_KNOWLEDGE = "knowledge_match"
    CATEGORY_DUPLICATE = "semantic_duplicate"
    CATEGORY_ANALYSIS = "analysis"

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
        question_pool = req.question_pool or []
        fail_reasons: List[str] = []
        fail_categories: Dict[str, int] = {}

        def add_failure(category: str, reason: str) -> None:
            fail_reasons.append(reason)
            fail_categories[category] = fail_categories.get(category, 0) + 1

        # 1. Schema 校验（字段完整性 / 类型合法 + 题干长度）
        schema_valid, schema_msg = QuestionValidator.schema_validate(question)
        if not schema_valid:
            add_failure(self.CATEGORY_SCHEMA, schema_msg)
        stem_reason = QuestionValidator.check_stem(question)
        if stem_reason:
            add_failure(self.CATEGORY_SCHEMA, stem_reason)

        # 2. 答案一致性（答案非空 / 在选项内 / 内容唯一）
        answer_reason = QuestionValidator.check_answer(question)
        answer_unique = answer_reason == ""
        if answer_reason:
            add_failure(self.CATEGORY_ANSWER, answer_reason)

        # 3. 选项冲突（表述重复 / 语义包含 / 互斥矛盾）
        has_conflict, conflicts = QuestionValidator.option_conflict_validate(question)
        for conflict in conflicts:
            add_failure(self.CATEGORY_OPTION, conflict)

        # 4. 知识点命中（非空 + 在锁定词表内）
        kp_empty_reason = QuestionValidator.check_knowledge_point(question)
        if kp_empty_reason:
            add_failure(self.CATEGORY_KNOWLEDGE, kp_empty_reason)
            knowledge_match = False
            knowledge_match_score = 0.0
        else:
            knowledge_match, knowledge_match_score = (
                QuestionValidator.knowledge_match_validate(question)
            )
            if not knowledge_match:
                add_failure(
                    self.CATEGORY_KNOWLEDGE,
                    f"知识点「{question.knowledge_point}」不在知识库内"
                    f"（最佳匹配度 {knowledge_match_score}）",
                )

        # 5. 语义查重（与已有题库对比）
        is_duplicate, similarity = QuestionValidator.semantic_duplicate_validate(
            question, question_pool
        )
        if is_duplicate:
            add_failure(
                self.CATEGORY_DUPLICATE,
                f"与题库题目语义重复（相似度 {similarity}）",
            )

        # 6. 产品级补充规则：例题必须带答案解析（错因诊断依赖）
        if not question.analysis or not question.analysis.strip():
            add_failure(self.CATEGORY_ANALYSIS, "缺少答案解析")

        # 7. 整体置信度：每失败一个维度扣 0.2，限制 0~1
        confidence = max(0.0, min(1.0, 1.0 - len(fail_categories) * 0.2))
        confidence = round(confidence, 2)
        is_valid = len(fail_reasons) == 0

        logger.info(
            f"[{self.agent_name}] 验证完成：题目={question.question_id or 'temp'}，"
            f"通过={is_valid}，置信度={confidence}，"
            f"失败分类={fail_categories or '无'}，"
            f"知识点匹配度={knowledge_match_score}，语义相似度={similarity}"
        )

        return ValidationReport(
            question_id=question.question_id or "temp",
            is_valid=is_valid,
            schema_valid=schema_valid,
            answer_unique=answer_unique,
            semantic_duplicate=not is_duplicate,   # 统一 True=通过：无重复
            knowledge_match=knowledge_match,       # 统一 True=通过：在词表内
            fail_reasons=fail_reasons,
            confidence_score=confidence,
            validate_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            knowledge_match_score=knowledge_match_score,
            semantic_similarity_score=similarity,
            option_conflicts=conflicts or None,
            fail_categories=fail_categories or None,
        )
