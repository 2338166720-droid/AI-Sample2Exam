import sys
import os
import contextvars
import uuid
from contextlib import contextmanager
from loguru import logger
from datetime import datetime

# ========== 0. 请求 ID 全链路追踪 ==========
# 使用 ContextVar 保存当前请求 ID，日志 patcher 自动注入到每条日志的 extra 中，
# HTTP 中间件 / Agent.run / 批量脚本均可通过 request_context 设置。
_request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id", default="-"
)


def new_request_id(prefix: str = "req") -> str:
    """生成短请求 ID，例如 ``req-1a2b3c4d5e6f``。"""
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def get_request_id() -> str:
    """获取当前上下文请求 ID（未设置时为 ``-``）。"""
    return _request_id_var.get()


def set_request_id(request_id: str | None = None) -> contextvars.Token:
    """设置当前上下文请求 ID，返回可用于 reset 的 token。"""
    return _request_id_var.set(request_id or new_request_id())


def reset_request_id(token: contextvars.Token) -> None:
    """恢复请求 ID 上下文。"""
    _request_id_var.reset(token)


@contextmanager
def request_context(request_id: str | None = None):
    """请求 ID 上下文管理器，退出时自动恢复。"""
    token = set_request_id(request_id)
    try:
        yield get_request_id()
    finally:
        reset_request_id(token)


def _inject_request_id(record) -> None:
    """loguru patcher：为每条日志注入当前请求 ID。"""
    record["extra"].setdefault("request_id", _request_id_var.get())


logger.configure(patcher=_inject_request_id)

# 日志存放目录
LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

# 移除默认控制台输出，自定义格式
logger.remove()

# ========== 1. 控制台输出格式 ==========
console_format = (
    "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
    "<level>{level: <8}</level> | "
    "<magenta>{extra[request_id]}</magenta> | "
    "<cyan>{name}</cyan>:<cyan>{line}</cyan> | "
    "<level>{message}</level>"
)
logger.add(
    sys.stdout,
    format=console_format,
    level="INFO",
    enqueue=True
)

# ========== 2. 文件输出格式（按天切割） ==========
file_format = (
    "{time:YYYY-MM-DD HH:mm:ss} | "
    "{level: <8} | "
    "{extra[request_id]} | "
    "{name}:{line} | "
    "{message}"
)
log_file = os.path.join(LOG_DIR, f"run_{datetime.now().strftime('%Y%m%d')}.log")
logger.add(
    log_file,
    format=file_format,
    level="DEBUG",
    rotation="00:00",
    retention="30 days",
    encoding="utf-8",
    enqueue=True
)

# ========== 3. 大模型调用专用日志方法 ==========
def log_llm_call(module: str, model: str, input_tokens: int, output_tokens: int,
                prompt_preview: str = "", response_preview: str = "", error: str = None):
    """
    统一记录大模型调用日志
    :param module: 调用模块名，如 "出题Agent" "验证Agent"
    :param model: 调用的模型名称
    :param input_tokens: 输入token数
    :param output_tokens: 输出token数
    :param prompt_preview: 输入片段（前100字即可）
    :param response_preview: 输出片段
    :param error: 异常信息（成功则为None）
    """
    total_tokens = input_tokens + output_tokens
    msg = (f"[LLM调用] 模块:{module} | 模型:{model} | "
           f"输入token:{input_tokens} | 输出token:{output_tokens} | 总计:{total_tokens}")
    if prompt_preview:
        msg += f" | 输入片段:{prompt_preview[:80]}"
    if response_preview:
        msg += f" | 输出片段:{response_preview[:80]}"

    if error:
        logger.error(f"{msg} | 异常:{error}")
    else:
        logger.info(msg)

# ========== 4. 对外导出统一logger ==========
__all__ = [
    "logger",
    "log_llm_call",
    "new_request_id",
    "get_request_id",
    "set_request_id",
    "reset_request_id",
    "request_context",
]
