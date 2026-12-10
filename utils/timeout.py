"""通用超时兜底工具（第四周步骤 4）。

Python 标准库没有跨平台的“强制终止线程”能力，这里采用**守护线程 + 等待超时**：
- 未超时：正常返回结果或抛出原异常；
- 已超时：主调用方立即收到 :class:`TimeoutError`，不会卡死；
- 工作线程为 daemon，即使底层库不响应也不会阻止主进程退出（可能泄漏一个线程，
  用于兜底演示/联调足够，后续可替换为进程池隔离）。

超时阈值通常由各 Agent 的 ``DEFAULT_TIMEOUT`` 指定；``None`` 表示不启用。
"""
from __future__ import annotations

import contextvars
import threading
from typing import Any, Callable, Optional, TypeVar

T = TypeVar("T")


def run_with_timeout(
    func: Callable[..., T],
    timeout: Optional[float],
    *args: Any,
    **kwargs: Any,
) -> T:
    """在守护线程中执行 ``func``，超过 ``timeout`` 秒抛出 ``TimeoutError``。

    ``timeout=None`` 时直接同步执行，不创建线程。
    会复制当前 ``contextvars`` 上下文（含请求 ID），保证子线程日志可追踪。
    """
    if timeout is None:
        return func(*args, **kwargs)
    if timeout <= 0:
        raise TimeoutError(f"执行超时（timeout={timeout}s）")

    box: dict = {}
    done = threading.Event()
    ctx = contextvars.copy_context()

    def _worker() -> None:
        try:
            box["value"] = ctx.run(func, *args, **kwargs)
        except BaseException as exc:  # noqa: BLE001 - 原样回传给调用线程
            box["error"] = exc
        finally:
            done.set()

    worker = threading.Thread(target=_worker, daemon=True, name="timeout-worker")
    worker.start()
    if not done.wait(timeout):
        raise TimeoutError(f"执行超时（>{timeout}s）")

    if "error" in box:
        raise box["error"]
    return box.get("value")


__all__ = ["run_with_timeout"]
