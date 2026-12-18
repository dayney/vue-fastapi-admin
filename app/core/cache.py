import time
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

_MISSING = object()


@dataclass(slots=True)
class _CacheEntry:
    value: Any
    expires_at: float | None = None


class LocalCache:
    """进程内轻量缓存：支持命名空间版本号失效、单键失效与可选 TTL 过期。"""

    def __init__(self) -> None:
        self._versions: defaultdict[str, int] = defaultdict(lambda: 1)
        self._store: dict[str, dict[tuple[int, str], _CacheEntry]] = defaultdict(dict)

    def get_version(self, namespace: str) -> int:
        """获取指定命名空间当前版本号。"""
        return self._versions[namespace]

    def bump_version(self, namespace: str) -> int:
        """递增指定命名空间版本号并清理旧缓存，实现整片命名空间 O(1) 失效。"""
        new_version = self._versions[namespace] + 1
        self._versions[namespace] = new_version
        self._store.pop(namespace, None)
        return new_version

    def invalidate(self, namespace: str) -> int:
        """失效指定命名空间下全部缓存（bump_version 别名）。"""
        return self.bump_version(namespace)

    def get(self, namespace: str, key: str, default: Any = None) -> Any:
        """读取指定命名空间与键下的缓存值；过期或版本号不匹配时返回 default。"""
        version = self._versions[namespace]
        ns_store = self._store.get(namespace)
        if not ns_store:
            return default
        entry = ns_store.get((version, key), _MISSING)
        if entry is _MISSING:
            return default
        assert isinstance(entry, _CacheEntry)
        if entry.expires_at is not None and time.monotonic() >= entry.expires_at:
            ns_store.pop((version, key), None)
            return default
        return entry.value

    def set(self, namespace: str, key: str, value: Any, *, ttl_seconds: float | None = None) -> None:
        """写入缓存值，可按需指定过期秒数。"""
        version = self._versions[namespace]
        expires_at = (time.monotonic() + ttl_seconds) if ttl_seconds is not None else None
        self._store[namespace][(version, key)] = _CacheEntry(value=value, expires_at=expires_at)

    def delete(self, namespace: str, key: str) -> None:
        """删除指定命名空间下的单个缓存键。"""
        version = self._versions[namespace]
        ns_store = self._store.get(namespace)
        if ns_store:
            ns_store.pop((version, key), None)

    def clear(self) -> None:
        """清空全部命名空间缓存并重置版本号。"""
        self._store.clear()
        self._versions.clear()


local_cache = LocalCache()
