import math
import time
from collections import defaultdict, deque
from collections.abc import Callable
from typing import Any

from fastapi import Depends, HTTPException, Request

from app.core.ctx import CTX_CLIENT_IP


def default_rate_limit_key(request: Request) -> str:
    """提取请求客户端标识用于限流计数（优先 CTX_CLIENT_IP / 代理头 / 连接 IP）。"""
    ctx_ip = CTX_CLIENT_IP.get()
    if ctx_ip:
        return ctx_ip
    forwarded_for = request.headers.get("x-forwarded-for", "").strip()
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip
    if request.client and request.client.host:
        return request.client.host
    return "anonymous"


class InMemoryRateLimiter:
    """基于进程内滑动窗口的时间戳限流器（非阻塞，适用于单进程异步服务）。"""

    def __init__(self) -> None:
        self._buckets: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def allow(self, scope: str, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        """检查当前请求是否允许通过，返回 (allowed, retry_after_seconds)。"""
        if limit <= 0 or window_seconds <= 0:
            raise ValueError("limit 与 window_seconds 必须为正整数")

        now = time.monotonic()
        cutoff = now - window_seconds
        bucket = self._buckets[(scope, key)]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= limit:
            retry_after = max(1, math.ceil(window_seconds - (now - bucket[0])))
            return False, retry_after

        bucket.append(now)
        return True, 0

    def check(self, scope: str, key: str, limit: int, window_seconds: int) -> None:
        """执行限流检查，超出阈值时 Fail-Fast 抛出 HTTP 429。"""
        allowed, retry_after = self.allow(scope, key, limit, window_seconds)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="请求过于频繁，请稍后再试",
                headers={"Retry-After": str(retry_after)},
            )

    def reset(self, scope: str | None = None) -> None:
        """重置指定作用域或全部限流计数（供测试或运维复位使用）。"""
        if scope is None:
            self._buckets.clear()
            return
        keys_to_remove = [k for k in self._buckets if k[0] == scope]
        for k in keys_to_remove:
            self._buckets.pop(k, None)


rate_limiter = InMemoryRateLimiter()


def rate_limit(
    scope: str,
    limit: int,
    window_seconds: int,
    *,
    key_func: Callable[[Request], str] | None = None,
) -> Any:
    """FastAPI 路由限流依赖工厂：按 scope + 客户端 key 限流，超限抛出 HTTP 429。"""
    resolver = key_func or default_rate_limit_key

    async def _rate_limit_dependency(request: Request) -> None:
        client_key = resolver(request)
        rate_limiter.check(scope, client_key, limit, window_seconds)

    return Depends(_rate_limit_dependency)
