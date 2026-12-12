"""In-memory fixed-window rate limits: chat per person, login per name and address."""

from collections.abc import Hashable
from functools import cache
import ipaddress
import time

from starlette.requests import Request

from src.config.settings import AuthConfig, get_settings
from src.domain.exceptions import RateLimitExceededError


class InMemoryRateLimiter[K: Hashable]:
    """Fixed-window counter. Resets on server restart — acceptable for 2 users."""

    def __init__(
        self, max_requests: int, window_seconds: int, message: str | None = None
    ) -> None:
        self._max = max_requests
        self._window = window_seconds
        self._message = (
            message
            or f"Rate limit exceeded — max {max_requests} requests per {window_seconds}s"
        )
        self._counters: dict[K, tuple[float, int]] = {}
        self._last_sweep = time.monotonic()

    def _sweep(self, now: float) -> None:
        """Drop counters whose window has ended, once per window, so keys a caller
        makes up (names, addresses) cannot grow memory without bound."""
        if now - self._last_sweep < self._window:
            return
        self._last_sweep = now
        self._counters = {
            key: entry
            for key, entry in self._counters.items()
            if now - entry[0] < self._window
        }

    def check(self, key: K) -> None:
        now = time.monotonic()
        self._sweep(now)
        entry = self._counters.get(key)
        if entry is None or now - entry[0] >= self._window:
            self._counters[key] = (now, 1)
            return
        window_start, count = entry
        if count >= self._max:
            raise RateLimitExceededError(self._message)
        self._counters[key] = (window_start, count + 1)

    def __len__(self) -> int:
        """The number of keys with a live counter."""
        return len(self._counters)

    def reset(self) -> None:
        self._counters.clear()


def client_address(request: Request) -> str:
    """The caller's address, as a rate-limit key: Fly-Client-IP, which Fly's
    proxy adds, or else the socket peer. An IPv6 address counts as its /64,
    the block one subscriber usually holds whole."""
    raw = request.headers.get("fly-client-ip") or (
        request.client.host if request.client else ""
    )
    try:
        address = ipaddress.ip_address(raw.strip())
    except ValueError:
        return raw or "unknown"
    if isinstance(address, ipaddress.IPv6Address):
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return str(address)


class LoginLimiter:
    """Limit password checks per name from one address, and per address: each
    login, and each check of a signed-in person's own password.

    Every attempt counts, so a guesser cannot learn a password by spacing
    failures between successes. No limit covers a name across addresses: the
    login page lists the names, so such a limit would let a stranger keep a
    person from logging in with their correct password.
    """

    def __init__(self, config: AuthConfig) -> None:
        window = config.login_window_seconds
        message = (
            "Too many attempts from this network. "
            f"Try again in {-(-window // 60)} minutes."
        )
        self._by_name = InMemoryRateLimiter[tuple[str, str]](
            config.login_attempts_per_name, window, message
        )
        self._by_address = InMemoryRateLimiter[str](
            config.login_attempts_per_address, window, message
        )

    def check(self, name: str, address: str) -> None:
        self._by_address.check(address)
        self._by_name.check((name.strip().casefold(), address))


@cache
def get_login_limiter() -> LoginLimiter:
    """The process's one login limiter, sized by the auth settings."""
    return LoginLimiter(get_settings().auth)
