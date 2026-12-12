"""题目质量全链路流水线：验证 + 校准 + 三级审核状态流转。

串联第三周多维度验证、模拟作答 + IRT 校准，形成
「题目输入 → 多维度验证 → 难度校准 → 三级状态标记」闭环。

第四周升级：落地「valid / pending_review / invalid」三级状态机——
- valid：验证 + 校准全通过，综合置信度 ≥ 0.8，自动通过；
- pending_review：验证通过但综合置信度 0.6~0.8，进入人工审核队列；
- invalid：验证不通过，直接驳回，不进入校准（节省算力）。

执行顺序：Schema 校验 → 业务规则校验 → 语义查重 →（编程题）代码验证 → 难度校准。
（本流水线面向 MCQuestion；编程题代码验证由 ValidateAgent 的 code 分支负责。）
"""
import time
from enum import Enum
from typing import Any, Dict, List, Optional

from agent.calibrate_agent import CalibrateAgent
from agent.validate_agent import ValidateAgent
from core.api_models import CalibrateDifficultyRequest, ValidateQuestionRequest
from core.schemas import MCQuestion
from utils.logger import logger


_validate_agent = ValidateAgent()
_calibrate_agent = CalibrateAgent()


class ReviewStatus(str, Enum):
    """三级审核状态（与前端审核页面枚举完全对齐）。"""

    VALID = "valid"                    # 自动通过
    PENDING_REVIEW = "pending_review"  # 待人工审核
    INVALID = "invalid"                # 自动驳回


class ConfidenceLevel(str, Enum):
    """置信度等级。"""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class QualityPipeline:
    """题目质量全链路流水线（类方法形式，无需实例化）。"""

    # 三级状态阈值：≥0.8 自动通过，0.6~0.8 待审核，<0.6 低置信（验证通过时仍入审核）
    REVIEW_PASS_THRESHOLD = 0.8
    REVIEW_PENDING_THRESHOLD = 0.6

    # 综合置信度中「验证置信度」与「校准置信度」的权重
    VALIDATION_WEIGHT = 0.5
    CALIBRATION_WEIGHT = 0.5

    @classmethod
    def process_single_question(
        cls,
        question: MCQuestion,
        knowledge_base: Optional[List[str]] = None,
        question_pool: Optional[List[MCQuestion]] = None,
        use_cache: bool = True,
    ) -> Dict[str, Any]:
        """单题全流程处理：验证 →（通过则）校准 → 三级状态标记。

        :param question: 待处理题目
        :param knowledge_base: 知识点库（预留；当前 ValidateAgent 使用默认锁定词表）
        :param question_pool: 语义查重对比题库
        :param use_cache: 是否启用验证/校准结果缓存（默认开启）
        :return: 质量报告 dict（question_id / review_status / confidence_level /
                 combined_confidence / validation_report / difficulty_params /
                 fail_reasons / pipeline_steps / elapsed_time）
        """
        start = time.perf_counter()
        question_id = question.question_id or "temp"

        # 1. 多维度验证
        logger.info(f"[quality_pipeline] 题目 {question_id} 开始多维度验证")
        val_resp = _validate_agent.run(
            ValidateQuestionRequest(
                question=question, question_pool=question_pool or [], use_cache=use_cache
            )
        )
        report = val_resp.data if val_resp.success else None
        if report is None or not report.is_valid:
            elapsed = round(time.perf_counter() - start, 4)
            logger.info(
                f"[quality_pipeline] 题目 {question_id} 验证不通过 → invalid，跳过校准，"
                f"失败原因 {len(report.fail_reasons) if report else 0} 条"
            )
            return cls._invalid_result(question, report, elapsed)

        logger.info(
            f"[quality_pipeline] 题目 {question_id} 验证通过（验证置信度 "
            f"{report.confidence_score}），开始难度校准"
        )

        # 2. 难度校准
        cal_resp = _calibrate_agent.run(
            CalibrateDifficultyRequest(questions=[question], use_cache=use_cache)
        )
        params = cal_resp.data[0] if cal_resp.success and cal_resp.data else None

        # 3. 综合置信度 = 验证置信度 × w1 + 校准置信度 × w2
        calibration_confidence = cls._calibration_confidence(params)
        combined = round(
            cls.VALIDATION_WEIGHT * report.confidence_score
            + cls.CALIBRATION_WEIGHT * calibration_confidence,
            4,
        )

        # 4. 按阈值映射三级审核状态 + 置信度等级
        review_status, confidence_level = cls._classify(combined)

        elapsed = round(time.perf_counter() - start, 4)
        logger.info(
            f"[quality_pipeline] 题目 {question_id} 处理完成：状态={review_status.value}，"
            f"置信度等级={confidence_level.value}，综合置信度={combined}，耗时={elapsed}s，"
            f"校准方法={params.calibrate_method if params else '无'}"
        )
        return {
            "question_id": question_id,
            "review_status": review_status.value,
            "confidence_level": confidence_level.value,
            "combined_confidence": combined,
            "validation_report": report.model_dump(mode="json"),
            "difficulty_params": params.model_dump(mode="json") if params else None,
            "fail_reasons": report.fail_reasons,
            "warnings": report.warnings,
            "notices": report.notices,
            "pipeline_steps": ["validation", "calibration"],
            "elapsed_time": elapsed,
        }

    @classmethod
    def batch_process(
        cls, questions: List[MCQuestion], use_cache: bool = True
    ) -> List[Dict[str, Any]]:
        """批量处理题目列表：逐题验证，通过的题目一起校准。"""
        if not questions:
            return []

        start = time.perf_counter()
        results: List[Optional[Dict[str, Any]]] = [None] * len(questions)
        passing: List[tuple] = []  # (index, question, report)

        # 1. 逐题验证（语义查重对比其余题目）
        for idx, question in enumerate(questions):
            pool = [other for j, other in enumerate(questions) if j != idx]
            val_resp = _validate_agent.run(
                ValidateQuestionRequest(
                    question=question, question_pool=pool, use_cache=use_cache
                )
            )
            report = val_resp.data if val_resp.success else None
            if report is None or not report.is_valid:
                results[idx] = cls._invalid_result(question, report, 0.0)
            else:
                passing.append((idx, question, report))

        # 2. 通过的题目一起校准（一次 IRT 估计，效率更高）
        if passing:
            cal_resp = _calibrate_agent.run(
                CalibrateDifficultyRequest(
                    questions=[q for _, q, _ in passing], use_cache=use_cache
                )
            )
            cal_params = cal_resp.data if cal_resp.success else None
            for k, (idx, question, report) in enumerate(passing):
                params = cal_params[k] if cal_params and k < len(cal_params) else None
                calibration_confidence = cls._calibration_confidence(params)
                combined = round(
                    cls.VALIDATION_WEIGHT * report.confidence_score
                    + cls.CALIBRATION_WEIGHT * calibration_confidence,
                    4,
                )
                review_status, confidence_level = cls._classify(combined)
                results[idx] = {
                    "question_id": question.question_id or "temp",
                    "review_status": review_status.value,
                    "confidence_level": confidence_level.value,
                    "combined_confidence": combined,
                    "validation_report": report.model_dump(mode="json"),
                    "difficulty_params": params.model_dump(mode="json") if params else None,
                    "fail_reasons": [],
                    "warnings": report.warnings,
                    "notices": report.notices,
                    "pipeline_steps": ["validation", "calibration"],
                    "elapsed_time": 0.0,
                }

        logger.info(
            f"[quality_pipeline] 批量处理完成：共 {len(questions)} 题，"
            f"通过验证 {len(passing)} 题，耗时 {round(time.perf_counter() - start, 4)}s"
        )
        return [r for r in results if r is not None]

    @classmethod
    def _classify(cls, combined: float):
        """按阈值映射三级审核状态 + 置信度等级。"""
        if combined >= cls.REVIEW_PASS_THRESHOLD:
            return ReviewStatus.VALID, ConfidenceLevel.HIGH
        if combined >= cls.REVIEW_PENDING_THRESHOLD:
            return ReviewStatus.PENDING_REVIEW, ConfidenceLevel.MEDIUM
        return ReviewStatus.PENDING_REVIEW, ConfidenceLevel.LOW

    @classmethod
    def _calibration_confidence(cls, params) -> float:
        """校准置信度：区分度归一化到 0~1（区分度越高，难度估计越可靠）。"""
        if params is None:
            return 0.5
        return max(0.0, min(1.0, params.discrimination / 2.0))

    @classmethod
    def _invalid_result(
        cls, question: MCQuestion, report, elapsed: float
    ) -> Dict[str, Any]:
        """构造验证失败时的质量报告（invalid，未进入校准环节）。"""
        confidence = report.confidence_score if report else 0.0
        return {
            "question_id": question.question_id or "temp",
            "review_status": ReviewStatus.INVALID.value,
            "confidence_level": ConfidenceLevel.LOW.value,
            "combined_confidence": confidence,
            "validation_report": report.model_dump(mode="json") if report else None,
            "difficulty_params": None,
            "fail_reasons": report.fail_reasons if report else ["验证 Agent 执行失败"],
            "warnings": report.warnings if report else [],
            "notices": report.notices if report else [],
            "pipeline_steps": ["validation"],
            "elapsed_time": elapsed,
        }
