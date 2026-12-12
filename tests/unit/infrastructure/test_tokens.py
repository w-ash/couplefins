import uuid

import jwt

from src.infrastructure.auth.tokens import (
    AccessToken,
    create_access_token,
    decode_access_token,
)

_SECRET = "test-secret-key-at-least-32-bytes!!"  # >=32 bytes for HS256 (RFC 7518 §3.2)


def _token(session_version: int = 0) -> AccessToken:
    return AccessToken(person_id=uuid.uuid4(), session_version=session_version)


def test_create_and_decode_roundtrip() -> None:
    token = _token(session_version=4)
    encoded = create_access_token(token, _SECRET, expires_minutes=60)
    assert decode_access_token(encoded, _SECRET) == token


def test_token_without_session_number_reads_as_zero() -> None:
    # Tokens signed before session numbers existed stay valid at number 0.
    person_id = uuid.uuid4()
    legacy = jwt.encode({"sub": str(person_id)}, _SECRET, algorithm="HS256")
    assert decode_access_token(legacy, _SECRET) == AccessToken(person_id, 0)


def test_non_integer_session_number_returns_none() -> None:
    bad = jwt.encode({"sub": str(uuid.uuid4()), "sv": "1"}, _SECRET, algorithm="HS256")
    assert decode_access_token(bad, _SECRET) is None


def test_expired_token_returns_none() -> None:
    encoded = create_access_token(_token(), _SECRET, expires_minutes=-1)
    assert decode_access_token(encoded, _SECRET) is None


def test_invalid_token_returns_none() -> None:
    assert decode_access_token("not-a-valid-token", _SECRET) is None


def test_wrong_secret_returns_none() -> None:
    encoded = create_access_token(_token(), _SECRET, expires_minutes=60)
    assert decode_access_token(encoded, "wrong-secret-key-at-least-32-bytes!!") is None


def test_empty_token_returns_none() -> None:
    assert decode_access_token("", _SECRET) is None
