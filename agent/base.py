"""Agent 基类与统一管线框架。

所有 Agent 继承 :class:`BaseAgent`，统一调用方式、异常处理与日志规范，
固化「入参校验 → 业务执行 → 日志记录 → 结构化返回」的标准执行流程，
保证各模块可替换、可独立测试、异常不崩溃。

子类约定：
1. 覆盖 ``agent_name`` 标识自身，日志与排障时用于定位模块；
2. 实现 :meth:`_validate_request`，负责入参校验（支持 dict 与模型实例
   两种入参），返回绑定 Pydantic 模型后的校验实例；
3. 实现 :meth:`_execute`，负责核心业务逻辑，返回可序列化结果。
"""
from abc import ABC, abstractmethod
from typing import Any, Optional
import time

from core.schemas import BaseResponse
from utils.logger import get_request_id, logger, new_request_id, request_context
from utils.timeout import run_with_timeout


class BaseAgent(ABC):
    """所有 Agent 的统一父类。

    对外只暴露 :meth:`run`，调用方式完全一致：``agent.run(request_data)``
    返回 :class:`BaseResponse`。业务异常在基类统一捕获，不会向调用方抛出，
    而是返回 ``success=False`` 的失败结构，保证上层链路不崩溃。

    第四周稳定性增强：
    - 每次调用自动生成/继承请求 ID，并通过 ContextVar 注入全链路日志；
    - 支持 ``DEFAULT_TIMEOUT`` / ``run(timeout=...)``，耗时操作超时自动返回
      标准化失败响应，不阻塞主进程；
    - 入参校验、业务执行、超时、未知异常统一兜底。
    """

    agent_name: str = "base_agent"
    # 子类可覆盖：单次执行超时秒数；None 表示不启用
    DEFAULT_TIMEOUT: Optional[float] = None

    def run(
        self,
        request_data: Any,
        request_id: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> BaseResponse:
        """统一入口：请求 ID → 入参校验 → 超时受控执行 → 结构化返回。

        :param request_data: 原始入参，支持 dict 或模型实例两种形态，
            具体校验规则由子类 :meth:`_validate_request` 定义。
        :param request_id: 可选，外部传入请求 ID（HTTP 中间件会透传）；
            缺省时自动生成。
        :param timeout: 可选，覆盖子类 ``DEFAULT_TIMEOUT``；None 表示使用默认值。
        :return: 统一返回结构，成功、超时或异常均不会抛出未处理异常。
        """
        effective_timeout = self.DEFAULT_TIMEOUT if timeout is None else timeout
        # 继承外层（HTTP 中间件 / 批量任务）已设置的请求 ID，保证全链路可串联
        current_rid = get_request_id()
        rid = request_id or (
            current_rid if current_rid and current_rid != "-" else new_request_id(self.agent_name)
        )
        start = time.perf_counter()

        with request_context(rid):
            try:
                # 1. 入参校验（子类绑定对应 Pydantic 模型）
                validated_req = self._validate_request(request_data)
                logger.info(f"[{self.agent_name}] 收到请求，开始执行")

                # 2. 执行核心业务逻辑（受超时保护）
                result = run_with_timeout(self._execute, effective_timeout, validated_req)
                elapsed = round(time.perf_counter() - start, 4)

                # 3. 成功日志记录
                logger.info(f"[{self.agent_name}] 执行成功，耗时={elapsed}s")

                # 4. 统一结构化返回
                return BaseResponse(success=True, data=result, msg="ok")

            except TimeoutError as e:
                logger.error(
                    f"[{self.agent_name}] 执行超时：{e}，已返回标准化超时响应"
                )
                return BaseResponse(
                    success=False,
                    data=None,
                    msg=f"执行超时：{e}（request_id={rid}）",
                )
            except Exception as e:
                logger.exception(f"[{self.agent_name}] 执行异常: {str(e)}")
                return BaseResponse(
                    success=False,
                    data=None,
                    msg=f"{str(e)}（request_id={rid}）",
                )

    @abstractmethod
    def _validate_request(self, request_data: Any) -> Any:
        """入参校验，子类必须实现，返回校验后的模型实例。

        :param request_data: 原始入参（dict 或模型实例）。
        :return: 校验后的模型实例，供 :meth:`_execute` 使用。
        :raises: 校验失败时抛出异常，由 :meth:`run` 统一捕获并转为失败返回。
        """
        pass

    @abstractmethod
    def _execute(self, validated_req: Any) -> Any:
        """核心业务逻辑，子类必须实现。

        :param validated_req: 经 :meth:`_validate_request` 校验后的模型实例。
        :return: 业务执行结果（须可序列化）。
        """
        pass
