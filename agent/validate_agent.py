"""验证 Agent：多维度自动验证，输出统一验证报告。

第三周升级：4 维度全量校验（Schema / 答案一致性 / 知识点命中 / 语义查重）
+ 选项冲突检测，支持按失败类型分类统计。

第四周整改：支持 frozen_bank_audit / new_generation 两种验证模式，区分 hard fail
与 warning——draft 标签、干扰项相关性、选项语义包含/矛盾等降级为 warning，避免把
真实题库大量误判为 invalid；同时输出失败明细（question_id/fail_category/similar_to/
similarity/matched_pattern/option_label/reason/suggested_action）。
"""
import re
from datetime import datetime
from typing import Any, Dict, List

import os

from agent.base import BaseAgent
from core.api_models import ValidateCodeRequest, ValidateQuestionRequest
from core.code_executor import CodeExecutor
from core.knowledge_boundary import check_knowledge_boundary
from core.schemas import MCQuestion, ValidationReport
from core.validator import QuestionValidator
from utils.cache import cache_enabled, make_cache_key, result_cache
from utils.logger import logger


class ValidateAgent(BaseAgent):
    """验证 Agent。

    输入：ValidateQuestionRequest（单道 MCQuestion + 可选 question_pool + 可选 mode）
    输出：ValidationReport

    四标志统一语义（True=通过/合格）：
    - schema_valid        结构合规（Pydantic + 题干长度/可解性）
    - answer_unique       答案唯一（答案在选项 key 中且内容唯一）
    - knowledge_match     知识点命中（声明知识点在锁定词表内）
    - semantic_duplicate  无语义重复（与题库相似度低于阈值）

    hard fail（导致 is_valid=False）：题干/选项/答案结构、知识点 ID、误解标签 ID。
    warning（不导致 invalid，仅记录）：选项语义包含/矛盾、选项歧义、
    答案/解析一致性、draft 标签（真实生成题）、无图风险。
    notice（已知基线提示，不计入 warning）：回退/占位题的 draft 标签
    （HJY 已确认为已知数据问题，前端默认过滤，待重生成后消除）。
    """

    agent_name = "validate_agent"
    # 单次验证超时（含整库语义查重），防止异常题库导致卡死
    DEFAULT_TIMEOUT = 60.0
    # HJY 复核完 96 个 draft 标签后，把环境变量设为 true 即可将 draft 标签升级为
    # hard fail（knowledge_mismatch）；默认 false，保持 warning/notice 口径。
    DRAFT_TAG_AS_HARD_FAIL = os.getenv("TAG_DRAFT_AS_FAILURE", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }

    # 失败分类键（6 大类标准标签，供 fail_categories 统计与日志使用）
    CATEGORY_SCHEMA = "schema_error"
    CATEGORY_ANSWER = "answer_error"
    CATEGORY_OPTION = "option_conflict"
    CATEGORY_KNOWLEDGE = "knowledge_mismatch"
    CATEGORY_DUPLICATE = "semantic_duplicate"

    SUGGESTED_ACTION = {
        "schema_error": "检查题干/选项/答案字段完整性与可解性",
        "answer_error": "修正答案或补充解析",
        "option_conflict": "调整选项，避免重复",
        "knowledge_mismatch": "对齐知识点命名到锁定词表",
        "semantic_duplicate": "改写题干，避免与题库题目重复",
    }

    def _validate_request(self, request_data: Any):
        """入参校验：支持 MC 题目（ValidateQuestionRequest）与编程题（ValidateCodeRequest）。"""
        if isinstance(request_data, (ValidateQuestionRequest, ValidateCodeRequest)):
            return request_data
        if isinstance(request_data, dict):
            if "code" in request_data:
                return ValidateCodeRequest(**request_data)
            return ValidateQuestionRequest(**request_data)
        raise ValueError(
            f"[{self.agent_name}] 入参类型错误，期望 "
            f"ValidateQuestionRequest/ValidateCodeRequest/dict，"
            f"实际为 {type(request_data).__name__}"
        )

    def _execute(self, req):
        """统一入口分发：编程题走代码执行分支，其余走 MC 多维度校验。"""
        if isinstance(req, ValidateCodeRequest):
            return self._execute_code(req)
        return self._execute_question(req)

    def _execute_code(self, req: ValidateCodeRequest) -> dict:
        """编程题验证分支：运行候选代码并逐组执行测试用例。"""
        test_cases = [case.model_dump() for case in req.test_cases]

        use_cache = getattr(req, "use_cache", True) and cache_enabled()
        cache_key = None
        if use_cache:
            cache_key = make_cache_key("validate_code", req.code, test_cases, req.timeout)
            hit, cached = result_cache.get(cache_key)
            if hit:
                logger.info(f"[{self.agent_name}] 缓存命中：编程题验证")
                cached["elapsed_time"] = 0.0
                return cached

        result = CodeExecutor.run_test_cases(req.code, test_cases, timeout=req.timeout)

        # 超时结果受机器负载影响，不缓存；其余确定性结果缓存
        if cache_key and result.get("error_type") != "timeout":
            result_cache.set(cache_key, result)

        logger.info(
            f"[{self.agent_name}] 编程题验证完成：通过={result['passed']}，"
            f"通过率={result['pass_rate']}，"
            f"通过 {result['passed_count']}/{result['total_count']}，"
            f"耗时={result['elapsed_time']}s，失败 {len(result['failures'])} 组"
        )
        return result

    @staticmethod
    def _question_fingerprint(question: MCQuestion) -> dict:
        """题目内容指纹（不含 question_id / 时间戳等无关元数据）。"""
        return {
            "question_type": question.question_type.value,
            "stem": question.stem,
            "options": sorted(question.options.items()),
            "answer": question.answer,
            "knowledge_point": question.knowledge_point,
            "difficulty": question.difficulty.value,
            "bloom_level": question.bloom_level.value,
            "misconception_tag": question.misconception_tag,
            "analysis": question.analysis,
            "source": question.source,
            "source_type": question.source_type,
            "primary_kp_id": question.primary_kp_id,
            "misconception_tag_id": question.misconception_tag_id,
            "is_placeholder": question.is_placeholder,
        }

    @staticmethod
    def _pool_fingerprint(pool: List[MCQuestion]) -> List[tuple]:
        """对比题库指纹（按 ID+题干排序，保证键稳定）。"""
        return sorted((q.question_id or "", q.stem or "") for q in pool)

    def _execute_question(self, req: ValidateQuestionRequest) -> ValidationReport:
        question = req.question
        question_pool = req.question_pool or []
        mode = getattr(req, "mode", None) or "new_generation"
        exclude_same_source = mode == "frozen_bank_audit"

        qid = question.question_id or "temp"

        # 0. 结果缓存：题目内容 + 模式 + 对比题库指纹
        use_cache = getattr(req, "use_cache", True) and cache_enabled()
        cache_key = None
        if use_cache:
            cache_key = make_cache_key(
                "validate_question",
                mode,
                # 口径开关参与缓存键，避免标签升级后仍命中旧口径结果
                self.DRAFT_TAG_AS_HARD_FAIL,
                "knowledge_boundary_v1",
                self._question_fingerprint(question),
                self._pool_fingerprint(question_pool),
            )
            hit, cached = result_cache.get(cache_key)
            if hit:
                logger.info(f"[{self.agent_name}] 缓存命中：题目={qid}")
                return cached

        fail_reasons: List[str] = []
        warnings: List[str] = []
        notices: List[str] = []
        fail_categories: Dict[str, int] = {}
        fail_details: List[dict] = []

        def add_failure(category: str, reason: str, **detail) -> None:
            fail_reasons.append(reason)
            fail_categories[category] = fail_categories.get(category, 0) + 1
            fail_details.append(self._make_detail(qid, category, reason, **detail))

        def add_warning(reason: str) -> None:
            warnings.append(reason)

        # 1. Schema（题干/选项/答案结构）→ hard fail
        schema_valid, schema_msg = QuestionValidator.schema_validate(question)
        if not schema_valid:
            add_failure(self.CATEGORY_SCHEMA, schema_msg)
        stem_reason = QuestionValidator.check_stem(question)
        if stem_reason:
            add_failure(self.CATEGORY_SCHEMA, stem_reason)
        solvability_reason = QuestionValidator.check_stem_solvability(question)
        if solvability_reason:
            add_failure(self.CATEGORY_SCHEMA, solvability_reason)

        # 2. 答案一致性 → hard fail
        answer_reason = QuestionValidator.check_answer(question)
        answer_unique = answer_reason == ""
        if answer_reason:
            add_failure(self.CATEGORY_ANSWER, answer_reason)

        # 3. 选项结构（重复）→ hard fail；选项语义包含/矛盾 → warning
        has_conflict, conflicts = QuestionValidator.option_conflict_validate(question)
        for conflict in conflicts:
            match = re.search(r'选项「([^」]+)」与「([^」]+)」', conflict)
            option_label = f"{match.group(1)},{match.group(2)}" if match else None
            if "表述重复" in conflict:
                matched_pattern = "表述重复"
                add_failure(
                    self.CATEGORY_OPTION, conflict,
                    matched_pattern=matched_pattern, option_label=option_label,
                )
            else:
                matched_pattern = "语义包含" if "语义包含" in conflict else ("互斥矛盾" if "互斥矛盾" in conflict else None)
                add_warning(conflict)

        # 3.1 选项歧义 → warning
        for ambiguity in QuestionValidator.check_option_ambiguity(question):
            add_warning(ambiguity)

        # 3.2 干扰项相关性：启发式噪声偏高（P1），暂不在流水线触发（方法保留，待收紧后启用）
        # for relevance_issue in QuestionValidator.check_distractor_tag_relevance(question):
        #     add_warning(relevance_issue)

        # 4. 知识点命中（非空 + 在锁定词表内）→ hard fail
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

        # 4.1 相邻知识点边界（仅新生成题 hard fail；冻结题库审计保持原口径）
        boundary = check_knowledge_boundary(question)
        if boundary and mode == "new_generation":
            add_failure(
                self.CATEGORY_KNOWLEDGE,
                f"知识点边界漂移：声明「{question.knowledge_point}」"
                f"（{boundary['declared_kp_id']}），但题干/选项聚焦"
                f"「{boundary['suggested_kp_name']}」"
                f"（建议 {boundary['suggested_kp_id']}；命中 {', '.join(boundary['matched_terms'][:5])}）",
                matched_pattern="knowledge_boundary",
                suggested_action=(
                    f"改挂 {boundary['suggested_kp_id']} 或重写为"
                    f" {boundary['declared_kp_id']} 范围内的题目"
                ),
            )
            knowledge_match = False
            knowledge_match_score = 0.0

        # 5. 语义查重（排除自身；frozen 模式排除同源）→ hard fail
        is_duplicate, similarity, similar_to = QuestionValidator.semantic_duplicate_detail(
            question, question_pool, exclude_same_source=exclude_same_source
        )
        if is_duplicate:
            add_failure(
                self.CATEGORY_DUPLICATE,
                f"与题库题目语义重复（相似度 {similarity}）",
                similar_to=similar_to,
                similarity=similarity,
            )

        # 6. 答案解析缺失 → hard fail（归入 answer_error）；答案/解析一致性 → warning
        if not question.analysis or not question.analysis.strip():
            add_failure(self.CATEGORY_ANSWER, "缺少答案解析")
        else:
            consistency_reason = QuestionValidator.check_answer_analysis_consistency(question)
            if consistency_reason:
                add_warning(consistency_reason)

        # 7. 误解标签 ID 存在 → hard fail（归入 knowledge_mismatch）；draft 标签 → warning
        tag_exists_reason = QuestionValidator.check_misconception_tag_exists(question)
        if tag_exists_reason:
            add_failure(self.CATEGORY_KNOWLEDGE, tag_exists_reason)
        tag_draft_reason = QuestionValidator.check_misconception_tag_informativeness(question)
        if tag_draft_reason:
            # 标签复核完成后可通过 TAG_DRAFT_AS_FAILURE=true 升级为 hard fail；
            # 复核前保持 warning/notice，避免把已知 draft 标签直接判 invalid。
            if self.DRAFT_TAG_AS_HARD_FAIL:
                add_failure(self.CATEGORY_KNOWLEDGE, tag_draft_reason)
            elif mode == "frozen_bank_audit" and self._is_known_placeholder(question):
                notices.append(tag_draft_reason)
            else:
                add_warning(tag_draft_reason)

        # 8. 无图风险 → warning
        media_reason = QuestionValidator.check_missing_image_risk(question)
        if media_reason:
            add_warning(media_reason)

        # 9. 整体置信度：按 hard fail 维度扣分，限制 0~1
        confidence = max(0.0, min(1.0, 1.0 - len(fail_categories) * 0.2))
        confidence = round(confidence, 2)
        is_valid = len(fail_reasons) == 0

        logger.info(
            f"[{self.agent_name}] 验证完成：题目={qid}，模式={mode}，"
            f"通过={is_valid}，置信度={confidence}，"
            f"失败分类={fail_categories or '无'}，警告数={len(warnings)}，"
            f"已知提示数={len(notices)}，"
            f"知识点匹配度={knowledge_match_score}，语义相似度={similarity}"
        )

        report = ValidationReport(
            question_id=qid,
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
            warnings=warnings,
            notices=notices,
            fail_details=fail_details or None,
            validation_status="valid" if is_valid else "invalid",
        )
        if cache_key:
            result_cache.set(cache_key, report)
        return report

    @staticmethod
    def _is_known_placeholder(question) -> bool:
        """是否为已知占位题：HJY 回退模板题或显式 is_placeholder 标记。"""
        if getattr(question, "is_placeholder", False):
            return True
        return (getattr(question, "source_type", "") or "") in {
            "kg_rag_deterministic_fallback"
        }

    @staticmethod
    def _make_detail(qid: str, category: str, reason: str, **extra) -> dict:
        """构造失败明细（对齐 P0-4 字段清单）。"""
        return {
            "question_id": qid,
            "fail_category": category,
            "similar_to": extra.get("similar_to"),
            "similarity": extra.get("similarity"),
            "matched_pattern": extra.get("matched_pattern"),
            "option_label": extra.get("option_label"),
            "reason": reason,
            "suggested_action": extra.get("suggested_action")
            or ValidateAgent.SUGGESTED_ACTION.get(category, ""),
        }
