"""In-memory fixed-window rate limits: chat per person, login per name and address."""

from collections.abc import Hashable
from functools import cache
import time

from starlette.requests import Request

from src.config.settings import AuthConfig, get_settings
from src.domain.exceptions import RateLimitExceededError


class InMemoryRateLimiter[K: Hashable]:
    """Fixed-window counter. Resets on server restart — acceptable for 2 users."""

    def __init__(self, max_requests: int, window_seconds: int) -> None:
        self._max = max_requests
        self._window = window_seconds
        self._counters: dict[K, tuple[float, int]] = {}

    def check(self, key: K) -> None:
        now = time.monotonic()
        entry = self._counters.get(key)
        if entry is None or now - entry[0] >= self._window:
            self._counters[key] = (now, 1)
            return
        window_start, count = entry
        if count >= self._max:
            raise RateLimitExceededError(
                f"Rate limit exceeded — max {self._max} requests per {self._window}s"
            )
        self._counters[key] = (window_start, count + 1)

    def reset(self) -> None:
        self._counters.clear()


def client_address(request: Request) -> str:
    """The caller's address. Fly's proxy sets Fly-Client-IP and overwrites any
    value the client sent; without it, the socket peer."""
    forwarded = request.headers.get("fly-client-ip")
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


class LoginLimiter:
    """Limit login attempts per name and per client address.

    Every attempt counts, so a guesser cannot learn a password by spacing
    failures between successes.
    """

    def __init__(self, config: AuthConfig) -> None:
        window = config.login_window_seconds
        self._by_name = InMemoryRateLimiter[str](config.login_attempts_per_name, window)
        self._by_address = InMemoryRateLimiter[str](
            config.login_attempts_per_address, window
        )

    def check(self, name: str, address: str) -> None:
        self._by_address.check(address)
        self._by_name.check(name.strip().casefold())


@cache
def get_login_limiter() -> LoginLimiter:
    """The process's one login limiter, sized by the auth settings."""
    return LoginLimiter(get_settings().auth)
