"""LRU 内存结果缓存工具（第四周步骤 4）。

用于缓存验证 / 校准等纯计算结果，避免同一题目重复消耗算力：
- LRU 淘汰策略，默认容量 1000 条；
- 默认 TTL 30 分钟，过期项在读取/写入时自动清理；
- 缓存键基于题目内容稳定哈希生成，相同内容自动命中；
- 线程安全（RLock），适配 FastAPI 多线程与批量脚本；
- 默认开启，可通过环境变量或 ``enabled`` 参数关闭，不影响原有业务逻辑。

环境变量：
- ``CACHE_ENABLED``      默认 ``true``，设为 ``false`` 全局关闭；
- ``CACHE_MAX_SIZE``     默认 ``1000``；
- ``CACHE_TTL_SECONDS``  默认 ``1800``。
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import threading
import time
from collections import OrderedDict
from typing import Any, Dict, Optional, Tuple


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off", ""}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


DEFAULT_MAX_SIZE = _env_int("CACHE_MAX_SIZE", 1000)
DEFAULT_TTL_SECONDS = _env_int("CACHE_TTL_SECONDS", 1800)
CACHE_ENABLED = _env_bool("CACHE_ENABLED", True)


def stable_serialize(value: Any) -> str:
    """把任意值稳定序列化为字符串（用于内容哈希，字典按键排序）。"""
    if isinstance(value, str):
        return value
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            default=str,
            separators=(",", ":"),
        )
    except (TypeError, ValueError):
        return repr(value)


def content_hash(value: Any) -> str:
    """内容哈希：SHA-256（十六进制）。"""
    return hashlib.sha256(stable_serialize(value).encode("utf-8")).hexdigest()


def make_cache_key(namespace: str, *parts: Any) -> str:
    """构造带命名空间的缓存键，例如 ``validate:<sha256>``。"""
    return f"{namespace}:{content_hash(parts)}"


class LRUCache:
    """线程安全的 TTL + LRU 内存缓存。

    - ``get`` 命中后把键移到队尾（最近使用）；
    - ``set`` 超出容量时淘汰队首（最久未使用）；
    - 过期项在 ``get`` / ``set`` / ``contains`` 时惰性清理；
    - 存取均做深拷贝，避免调用方修改缓存中的对象污染后续命中结果。
    """

    _CLEANUP_INTERVAL = 64  # 每 N 次写入触发一次全量过期清理

    def __init__(
        self,
        maxsize: int = DEFAULT_MAX_SIZE,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
        enabled: bool = True,
    ):
        self.maxsize = max(1, int(maxsize))
        self.ttl = max(0, int(ttl_seconds))
        self.enabled = bool(enabled)
        self._data: "OrderedDict[str, Tuple[float, Any]]" = OrderedDict()
        self._lock = threading.RLock()
        self._set_count = 0
        self.hits = 0
        self.misses = 0
        self.evictions = 0
        self.expired = 0

    # ---------- 核心读写 ----------
    def get(self, key: str) -> Tuple[bool, Any]:
        """获取缓存，返回 ``(是否命中, 值)``；未命中或已过期返回 ``(False, None)``。"""
        if not self.enabled or not key:
            return False, None
        now = time.monotonic()
        with self._lock:
            item = self._data.get(key)
            if item is None:
                self.misses += 1
                return False, None
            expire_at, value = item
            if self._is_expired(expire_at, now):
                del self._data[key]
                self.expired += 1
                self.misses += 1
                return False, None
            self._data.move_to_end(key)
            self.hits += 1
            return True, copy.deepcopy(value)

    def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        """写入缓存；自动清理过期项并淘汰最久未使用项。"""
        if not self.enabled or not key or value is None:
            return
        ttl = self.ttl if ttl_seconds is None else max(0, int(ttl_seconds))
        expire_at = time.monotonic() + ttl
        with self._lock:
            if key in self._data:
                del self._data[key]
            self._data[key] = (expire_at, copy.deepcopy(value))
            self._data.move_to_end(key)
            self._set_count += 1

            if ttl <= 0 or self._set_count % self._CLEANUP_INTERVAL == 0:
                self._purge_expired_locked()
            while len(self._data) > self.maxsize:
                self._data.popitem(last=False)
                self.evictions += 1

    def delete(self, key: str) -> bool:
        with self._lock:
            return self._data.pop(key, None) is not None

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def contains(self, key: str) -> bool:
        if not self.enabled or not key:
            return False
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return False
            if self._is_expired(item[0], time.monotonic()):
                del self._data[key]
                self.expired += 1
                return False
            return True

    # ---------- 统计 ----------
    def size(self) -> int:
        with self._lock:
            self._purge_expired_locked()
            return len(self._data)

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            total = self.hits + self.misses
            return {
                "enabled": self.enabled,
                "size": len(self._data),
                "maxsize": self.maxsize,
                "ttl_seconds": self.ttl,
                "hits": self.hits,
                "misses": self.misses,
                "hit_rate": round(self.hits / total, 4) if total else 0.0,
                "evictions": self.evictions,
                "expired": self.expired,
            }

    def configure(
        self,
        maxsize: Optional[int] = None,
        ttl_seconds: Optional[int] = None,
        enabled: Optional[bool] = None,
    ) -> None:
        """运行时调整缓存配置（主要供演示/测试使用）。"""
        with self._lock:
            if maxsize is not None:
                self.maxsize = max(1, int(maxsize))
            if ttl_seconds is not None:
                self.ttl = max(0, int(ttl_seconds))
            if enabled is not None:
                self.enabled = bool(enabled)
            while len(self._data) > self.maxsize:
                self._data.popitem(last=False)
                self.evictions += 1

    # ---------- 内部 ----------
    @staticmethod
    def _is_expired(expire_at: float, now: float) -> bool:
        return expire_at <= now

    def _purge_expired_locked(self) -> None:
        if not self._data:
            return
        now = time.monotonic()
        # 过期时间可能不同（支持单条 TTL），遍历清理保证正确性
        expired_keys = [k for k, (exp, _) in self._data.items() if self._is_expired(exp, now)]
        for key in expired_keys:
            del self._data[key]
            self.expired += 1


# 全局共享缓存实例（验证 / 校准 / 其他纯计算共用）
result_cache = LRUCache(
    maxsize=DEFAULT_MAX_SIZE, ttl_seconds=DEFAULT_TTL_SECONDS, enabled=CACHE_ENABLED
)


def cache_enabled() -> bool:
    """缓存是否全局启用（受环境变量与运行时 configure 共同控制）。"""
    return result_cache.enabled


__all__ = [
    "LRUCache",
    "result_cache",
    "cache_enabled",
    "stable_serialize",
    "content_hash",
    "make_cache_key",
    "DEFAULT_MAX_SIZE",
    "DEFAULT_TTL_SECONDS",
    "CACHE_ENABLED",
]
