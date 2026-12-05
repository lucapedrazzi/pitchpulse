"""Rate limiter in-memory sliding window per la protezione degli endpoint di autenticazione."""

from collections import defaultdict, deque
import threading
import time

from fastapi import HTTPException, Request, status


class RateLimiter:
    """Limitatore thread-safe a finestra mobile basato su chiavi IP + scope."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - bucket[0])) + 1)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Troppi tentativi ravvicinati. Riprova tra poco.",
                    headers={"Retry-After": str(retry_after)},
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


auth_rate_limiter = RateLimiter()


def rate_limit_dependency(scope: str, max_requests: int, window_seconds: int):
    """Restituisce una dependency FastAPI che limita le richieste per IP sullo scope indicato."""

    def _limiter(request: Request) -> None:
        forwarded_for = request.headers.get("x-forwarded-for", "")
        client_ip = (
            forwarded_for.split(",")[0].strip()
            if forwarded_for
            else (request.client.host if request.client else "unknown")
        )
        auth_rate_limiter.check(f"{scope}:{client_ip}", max_requests, window_seconds)

    return _limiter
