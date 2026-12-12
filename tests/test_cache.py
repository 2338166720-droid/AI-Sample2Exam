"""第四周步骤 4：LRU 结果缓存工具单元测试。"""
from __future__ import annotations

import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.cache import LRUCache, content_hash, make_cache_key


def test_set_get_roundtrip():
    cache = LRUCache(maxsize=10, ttl_seconds=60)
    cache.set("k1", {"a": 1})
    hit, value = cache.get("k1")
    assert hit is True
    assert value == {"a": 1}
    assert cache.stats()["hits"] == 1


def test_miss_and_disabled():
    cache = LRUCache(maxsize=10, ttl_seconds=60)
    assert cache.get("missing") == (False, None)

    disabled = LRUCache(enabled=False)
    disabled.set("k", 1)
    assert disabled.get("k") == (False, None)
    assert disabled.size() == 0


def test_ttl_expiry():
    # 显式 TTL=0：写入即过期
    cache = LRUCache(maxsize=10, ttl_seconds=0)
    cache.set("k", "v", ttl_seconds=0)
    assert cache.get("k") == (False, None)

    # 默认 TTL 为 0 时同样立即过期，并计入过期统计
    cache2 = LRUCache(maxsize=10, ttl_seconds=0)
    cache2.set("k", "v")
    assert cache2.get("k") == (False, None)
    assert cache2.stats()["expired"] >= 1


def test_lru_eviction():
    cache = LRUCache(maxsize=2, ttl_seconds=60)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.get("a")  # a 变为最近使用
    cache.set("c", 3)  # 淘汰 b
    assert cache.contains("a") is True
    assert cache.contains("b") is False
    assert cache.contains("c") is True
    assert cache.stats()["evictions"] == 1


def test_deepcopy_isolation():
    cache = LRUCache(maxsize=10, ttl_seconds=60)
    original = {"items": [1, 2]}
    cache.set("k", original)
    original["items"].append(3)
    hit, value = cache.get("k")
    assert hit and value == {"items": [1, 2]}
    value["items"].append(4)  # 修改返回值不应影响缓存
    assert cache.get("k")[1] == {"items": [1, 2]}


def test_content_hash_and_key_stability():
    a = {"stem": "题干", "options": {"A": "1", "B": "2"}}
    b = {"options": {"B": "2", "A": "1"}, "stem": "题干"}
    assert content_hash(a) == content_hash(b)  # 字典顺序无关
    assert make_cache_key("validate", a) == make_cache_key("validate", b)
    assert make_cache_key("validate", a) != make_cache_key("calibrate", a)


def test_configure_and_clear():
    cache = LRUCache(maxsize=5, ttl_seconds=60)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.configure(maxsize=1)
    assert cache.size() == 1
    cache.clear()
    assert cache.size() == 0


# ---------- 边界场景：容量下限、空键、单条 TTL、统计分母 ----------
def test_capacity_minimum_is_one():
    # maxsize 会被钳制到 1，写入第二项触发淘汰
    cache = LRUCache(maxsize=0, ttl_seconds=60)
    assert cache.maxsize == 1
    cache.set("a", 1)
    cache.set("b", 2)
    assert cache.size() == 1
    assert cache.contains("a") is False
    assert cache.contains("b") is True
    assert cache.stats()["evictions"] == 1


def test_empty_key_and_none_value_ignored():
    cache = LRUCache(maxsize=10, ttl_seconds=60)
    cache.set("", 1)
    cache.set("k", None)
    assert cache.size() == 0
    assert cache.get("") == (False, None)
    assert cache.get("k") == (False, None)


def test_delete_and_contains_expired():
    cache = LRUCache(maxsize=10, ttl_seconds=60)
    cache.set("k", "v")
    assert cache.delete("k") is True
    assert cache.delete("k") is False
    assert cache.contains("k") is False

    cache.set("short", "v", ttl_seconds=0)
    assert cache.contains("short") is False
    assert cache.stats()["expired"] >= 1


def test_stats_hit_rate_boundaries():
    cache = LRUCache(maxsize=10, ttl_seconds=60)
    assert cache.stats()["hit_rate"] == 0.0  # 无请求时分母为 0
    cache.set("k", 1)
    cache.get("k")
    assert cache.stats()["hit_rate"] == 1.0
    cache.get("missing")
    assert cache.stats()["hit_rate"] == 0.5
    assert cache.stats()["misses"] == 1


def test_single_entry_ttl_override_and_default_ttl():
    cache = LRUCache(maxsize=10, ttl_seconds=9999)
    cache.set("keep", "v", ttl_seconds=9999)
    cache.set("drop", "v", ttl_seconds=0)
    assert cache.get("keep") == (True, "v")
    assert cache.get("drop") == (False, None)
    assert cache.ttl == 9999
