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
        # Never a value only a client off Fly's proxy could send: all such share one key.
        return "unparsed"
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return str(address)


class LoginLimiter:
    """Limit password checks: each login, and each check of a signed-in
    person's own password.

    A device without a known-device cookie for the name meets three budgets:
    per name from its address, per address, and per name across all addresses.
    The last slows a guesser with many addresses; a person's own known devices
    are exempt from all three, so no stranger can keep them out. A known device
    meets a budget of its own instead, so a stolen cookie does not give
    unlimited guesses. Every attempt counts, right or wrong.
    """

    def __init__(self, config: AuthConfig) -> None:
        window = config.login_window_seconds
        minutes = -(-window // 60)
        network = (
            f"Too many attempts from this network. Try again in {minutes} minutes."
        )
        everywhere = (
            f"Too many attempts for this name. Try again in {minutes} minutes, "
            "or log in on a device you have used before."
        )
        self._by_name_at_address = InMemoryRateLimiter[tuple[str, str]](
            config.login_attempts_per_name, window, network
        )
        self._by_address = InMemoryRateLimiter[str](
            config.login_attempts_per_address, window, network
        )
        self._by_name = InMemoryRateLimiter[str](
            config.login_attempts_per_name_everywhere, window, everywhere
        )
        self._by_device = InMemoryRateLimiter[str](
            config.login_attempts_per_known_device,
            window,
            f"Too many attempts on this device. Try again in {minutes} minutes.",
        )

    def check(self, name: str, address: str, device_id: str | None = None) -> None:
        """Count an attempt; ``device_id`` is the known device's, or None."""
        if device_id is not None:
            self._by_device.check(device_id)
            return
        key = name.strip().casefold()
        self._by_address.check(address)
        self._by_name_at_address.check((key, address))
        self._by_name.check(key)


@cache
def get_login_limiter() -> LoginLimiter:
    """The process's one login limiter, sized by the auth settings."""
    return LoginLimiter(get_settings().auth)
