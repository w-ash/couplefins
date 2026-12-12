from unittest.mock import MagicMock

import pytest

from src.config.settings import AuthConfig
from src.domain.exceptions import RateLimitExceededError
from src.interface.api.rate_limit import LoginLimiter, client_address


def _limiter(per_name: int = 2, per_address: int = 3) -> LoginLimiter:
    return LoginLimiter(
        AuthConfig(
            login_attempts_per_name=per_name,
            login_attempts_per_address=per_address,
        )
    )


def test_refuses_a_name_past_its_limit_in_any_case_or_spacing() -> None:
    limiter = _limiter()
    limiter.check("Alice", "1.1.1.1")
    limiter.check(" alice ", "2.2.2.2")
    with pytest.raises(RateLimitExceededError):
        limiter.check("ALICE", "3.3.3.3")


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


def test_client_address_falls_back_to_the_socket_peer() -> None:
    assert client_address(_request({}, "10.0.0.1")) == "10.0.0.1"
    assert client_address(_request({}, None)) == "unknown"
