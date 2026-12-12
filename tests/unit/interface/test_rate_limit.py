from unittest.mock import MagicMock

import pytest

from src.config.settings import AuthConfig
from src.domain.exceptions import RateLimitExceededError
from src.interface.api import rate_limit
from src.interface.api.rate_limit import (
    InMemoryRateLimiter,
    LoginLimiter,
    client_address,
)


def _limiter(
    per_name: int = 2,
    per_address: int = 3,
    everywhere: int = 100,
    per_device: int = 100,
) -> LoginLimiter:
    return LoginLimiter(
        AuthConfig(
            login_attempts_per_name=per_name,
            login_attempts_per_address=per_address,
            login_attempts_per_name_everywhere=everywhere,
            login_attempts_per_known_device=per_device,
        )
    )


def test_refuses_a_name_past_its_limit_in_any_case_or_spacing() -> None:
    limiter = _limiter()
    limiter.check("Alice", "1.1.1.1")
    limiter.check(" alice ", "1.1.1.1")
    with pytest.raises(RateLimitExceededError):
        limiter.check("ALICE", "1.1.1.1")


def test_a_strangers_attempts_never_block_the_name_elsewhere() -> None:
    limiter = _limiter(per_name=2, per_address=100)
    for address in ("6.6.6.1", "6.6.6.2", "6.6.6.3"):
        limiter.check("Alice", address)
        limiter.check("Alice", address)
        with pytest.raises(RateLimitExceededError):
            limiter.check("Alice", address)
    limiter.check("Alice", "1.1.1.1")


def test_refuses_an_address_past_its_limit_across_names() -> None:
    limiter = _limiter(per_name=10)
    for name in ("Alice", "Bob", "Carol"):
        limiter.check(name, "1.1.1.1")
    with pytest.raises(RateLimitExceededError):
        limiter.check("Dave", "1.1.1.1")


def test_other_names_and_addresses_are_unaffected() -> None:
    limiter = _limiter()
    limiter.check("Alice", "1.1.1.1")
    limiter.check("Alice", "1.1.1.1")
    limiter.check("Bob", "2.2.2.2")


def _request(headers: dict[str, str], host: str | None) -> MagicMock:
    request = MagicMock()
    request.headers = headers
    request.client = MagicMock(host=host) if host else None
    return request


def test_client_address_prefers_fly_client_ip() -> None:
    request = _request({"fly-client-ip": "203.0.113.9"}, "10.0.0.1")
    assert client_address(request) == "203.0.113.9"


def test_a_name_is_limited_across_addresses_for_unknown_devices() -> None:
    limiter = _limiter(per_name=10, per_address=10, everywhere=3)
    for n in range(3):
        limiter.check("Alice", f"203.0.113.{n}")
    with pytest.raises(RateLimitExceededError, match="device you have used before"):
        limiter.check("Alice", "203.0.113.99")


def test_client_address_reads_an_ipv4_mapped_address_as_ipv4() -> None:
    one = client_address(_request({"fly-client-ip": "::ffff:203.0.113.5"}, None))
    other = client_address(_request({"fly-client-ip": "::ffff:198.51.100.9"}, None))
    assert one == "203.0.113.5"
    assert other == "198.51.100.9"


def test_client_address_never_keys_by_an_unparsed_value() -> None:
    for raw in ("garbage", "1.2.3.4, 5.6.7.8", "x" * 60_000):
        assert client_address(_request({"fly-client-ip": raw}, None)) == "unparsed"


def test_client_address_keys_ipv6_by_its_64() -> None:
    one = client_address(_request({"fly-client-ip": "2001:db8:1:2::1"}, None))
    other = client_address(_request({"fly-client-ip": "2001:db8:1:2:ffff::9"}, None))
    elsewhere = client_address(_request({"fly-client-ip": "2001:db8:1:3::1"}, None))
    assert one == other == "2001:db8:1:2::/64"
    assert elsewhere != one


def test_refusal_reads_plainly() -> None:
    limiter = _limiter(per_name=1)
    limiter.check("Alice", "1.1.1.1")
    with pytest.raises(
        RateLimitExceededError, match="Too many attempts from this network"
    ):
        limiter.check("Alice", "1.1.1.1")


def test_client_address_falls_back_to_the_socket_peer() -> None:
    assert client_address(_request({}, "10.0.0.1")) == "10.0.0.1"
    assert client_address(_request({}, None)) == "unparsed"


def test_counters_from_ended_windows_are_dropped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = [1000.0]
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: clock[0])
    limiter = InMemoryRateLimiter[str](max_requests=1, window_seconds=60)
    for name in ("a", "b", "c"):
        limiter.check(name)

    clock[0] += 61
    limiter.check("d")

    assert len(limiter) == 1
