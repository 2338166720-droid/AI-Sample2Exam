"""校准 Agent：模拟学生作答 + IRT 估算题目难度与区分度参数。

第三周：填充真实校准逻辑，串联第三周步骤3（分层模拟学生作答）与
步骤4（IRT 难度校准），输出标准化 DifficultyParams。
"""
from typing import Any, List

from agent.base import BaseAgent
from core.api_models import CalibrateDifficultyRequest
from core.irt_calibrator import IRTCalibrator
from core.schemas import DifficultyParams
from core.simulated_student import SimulatedStudent
from utils.cache import cache_enabled, make_cache_key, result_cache
from utils.logger import logger


class CalibrateAgent(BaseAgent):
    """校准 Agent。

    输入：CalibrateDifficultyRequest（题目列表 + 校准方法）
    输出：list[DifficultyParams]

    流程：按题目难度分层模拟学生作答 → 生成作答矩阵 → IRT 2PL 估计难度/区分度。

    第三周步骤5：本 Agent 被 QualityPipeline 串联调用（多维度验证 → 难度校准 → 审核标记）。
    """

    agent_name = "calibrate_agent"
    # 单次校准超时：girth 2PL 在异常大样本下可能长时间不返回
    DEFAULT_TIMEOUT = 120.0

    # 每道题的模拟作答样本数（满足 IRT 参数估计样本量）
    SAMPLE_PER_QUESTION = 200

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
        if not req.questions:
            return []

        question_ids = [q.question_id or f"Q{i + 1}" for i, q in enumerate(req.questions)]
        difficulties = [q.difficulty for q in req.questions]

        # 0. 结果缓存：同一批题目 + 相同参数直接复用（IRT 估计依赖整批题目）
        use_cache = getattr(req, "use_cache", True) and cache_enabled()
        cache_key = None
        if use_cache:
            cache_key = make_cache_key(
                "calibrate",
                req.method,
                getattr(req, "seed", None),
                self.SAMPLE_PER_QUESTION,
                [
                    (
                        q.question_id,
                        q.stem,
                        sorted(q.options.items()),
                        q.answer,
                        q.difficulty.value,
                    )
                    for q in req.questions
                ],
            )
            hit, cached = result_cache.get(cache_key)
            if hit:
                logger.info(
                    f"[{self.agent_name}] 缓存命中：校准题目数={len(req.questions)}"
                )
                return cached

        # 1. 分层模拟学生作答（第三周步骤3）
        response_matrix = SimulatedStudent.batch_simulate(
            difficulties,
            sample_per_question=self.SAMPLE_PER_QUESTION,
            seed=getattr(req, "seed", None),
        )
        # 2. IRT 难度校准（第三周步骤4）
        params = IRTCalibrator.calibrate(response_matrix, question_ids)

        if cache_key:
            result_cache.set(cache_key, params)

        logger.info(
            f"[{self.agent_name}] 校准完成：题目数={len(params)}，"
            f"样本/题={self.SAMPLE_PER_QUESTION}，"
            f"方法={params[0].calibrate_method if params else '无'}"
        )
        return params
