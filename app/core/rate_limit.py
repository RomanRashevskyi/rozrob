"""Rate limiting: ковзне вікно в пам'яті процесу.

Для кількох воркерів / мікросервісів лічильники треба винести в спільне сховище (Redis):
інтерфейс `hit()` для цього не зміниться.
"""

import hashlib
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from starlette.requests import Request

from app.core.config import settings
from app.core.exceptions import TooManyRequestsError


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    retry_after: float = 0.0  # секунд до наступної дозволеної спроби


class SlidingWindowRateLimiter:
    """Дозволяє не більше `limit` подій за `window_seconds` для кожного ключа.

    Заблоковані спроби не записуються, тож затяте «стукання» не продовжує блокування.
    Кількість ключів обмежена (`max_keys`): інакше атакувальник міг би вичерпати пам'ять,
    генеруючи унікальні ключі.
    """

    def __init__(
        self, *, max_keys: int = 10_000, time_func: Callable[[], float] = time.monotonic
    ) -> None:
        self._max_keys = max_keys
        self._time = time_func
        self._events: dict[str, tuple[deque[float], float]] = {}

    def hit(self, key: str, limit: int, window_seconds: float) -> RateLimitResult:
        now = self._time()
        entry = self._events.get(key)
        if entry is None:
            if len(self._events) >= self._max_keys:
                self._make_room(now)
            entry = (deque(), window_seconds)
            self._events[key] = entry
        timestamps, _ = entry

        cutoff = now - window_seconds
        while timestamps and timestamps[0] <= cutoff:
            timestamps.popleft()

        if len(timestamps) >= limit:
            return RateLimitResult(allowed=False, retry_after=timestamps[0] + window_seconds - now)
        timestamps.append(now)
        return RateLimitResult(allowed=True)

    def reset(self) -> None:
        self._events.clear()

    def __len__(self) -> int:
        return len(self._events)

    def _make_room(self, now: float) -> None:
        expired = [
            key
            for key, (timestamps, window) in self._events.items()
            if not timestamps or timestamps[-1] <= now - window
        ]
        for key in expired:
            del self._events[key]
        while len(self._events) >= self._max_keys:
            del self._events[next(iter(self._events))]  # найстаріший ключ


rate_limiter = SlidingWindowRateLimiter()


def client_ip(request: Request, trusted_proxy_count: int) -> str:
    """IP клієнта. X-Forwarded-For береться лише якщо задано кількість довірених проксі:
    інакше клієнт сам підставив би будь-яке значення й обійшов ліміт."""
    if trusted_proxy_count > 0:
        forwarded = request.headers.get("x-forwarded-for", "")
        parts = [part.strip() for part in forwarded.split(",") if part.strip()]
        if len(parts) >= trusted_proxy_count:
            return parts[-trusted_proxy_count]
    return request.client.host if request.client else "unknown"


def enforce_ip_limit(limiter: SlidingWindowRateLimiter, request: Request) -> None:
    """Загальний ліміт для ендпоінтів автентифікації (на IP)."""
    if not settings.rate_limit_enabled:
        return
    ip = client_ip(request, settings.trusted_proxy_count)
    result = limiter.hit(
        f"auth:{ip}", settings.rate_limit_auth_requests, settings.rate_limit_window_seconds
    )
    if not result.allowed:
        raise TooManyRequestsError(_ceil(result.retry_after))


def enforce_login_limit(limiter: SlidingWindowRateLimiter, request: Request, email: str) -> None:
    """Ліміт спроб входу для пари (IP, email): сповільнює підбір пароля до конкретного акаунта.
    Пара, а не лише email, щоб сторонній не міг заблокувати чужий акаунт, спамлячи запитами."""
    if not settings.rate_limit_enabled:
        return
    ip = client_ip(request, settings.trusted_proxy_count)
    digest = hashlib.sha256(email.strip().lower().encode()).hexdigest()[:16]
    result = limiter.hit(
        f"login:{ip}:{digest}",
        settings.rate_limit_login_attempts,
        settings.rate_limit_window_seconds,
    )
    if not result.allowed:
        raise TooManyRequestsError(_ceil(result.retry_after))


def _ceil(seconds: float) -> int:
    whole = int(seconds)
    return whole if whole >= seconds else whole + 1
