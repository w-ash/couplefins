from datetime import UTC, datetime, timedelta
import json
from urllib.parse import parse_qs, urlparse
import uuid

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
import httpx
import jwt
import pytest

from src.config.settings import AppleConfig
from src.domain.exceptions import AuthenticationError
from src.infrastructure.auth.apple import (
    APPLE_ISSUER,
    AppleFlow,
    AppleSignIn,
    decode_flow,
    encode_flow,
)

_SECRET = "x" * 32
_CLIENT_ID = "com.example.web"
_SUB = "001234.abcdef.0001"
_KID = "apple-test-key"

_EC_KEY = ec.generate_private_key(ec.SECP256R1())
_RSA_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _config() -> AppleConfig:
    return AppleConfig(
        team_id="TEAM123456",
        client_id=_CLIENT_ID,
        key_id="KEY1234567",
        private_key=_EC_KEY.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode(),
        redirect_uri="https://example.com/api/v1/auth/apple/callback",
    )


def _id_token(**overrides: object) -> str:
    now = datetime.now(UTC)
    claims: dict[str, object] = {
        "iss": APPLE_ISSUER,
        "aud": _CLIENT_ID,
        "sub": _SUB,
        "nonce": "the-nonce",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    claims.update(overrides)
    return jwt.encode(claims, _RSA_KEY, algorithm="RS256", headers={"kid": _KID})


def _jwks() -> str:
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(_RSA_KEY.public_key()))
    jwk.update({"kid": _KID, "alg": "RS256", "use": "sig"})
    return json.dumps({"keys": [jwk]})


class _FakeApple:
    """Stands in for appleid.apple.com and records the token request."""

    def __init__(self, id_token: str, token_status: int = 200) -> None:
        self.id_token = id_token
        self.token_status = token_status
        self.token_form: dict[str, list[str]] = {}

    def handler(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/auth/token":
            self.token_form = parse_qs(request.content.decode())
            return httpx.Response(self.token_status, json={"id_token": self.id_token})
        return httpx.Response(200, text=_jwks())

    def client(self) -> AppleSignIn:
        return AppleSignIn(_config(), transport=httpx.MockTransport(self.handler))


# ── Flow state ──


def test_flow_round_trips() -> None:
    person_id = uuid.uuid4()
    flow = AppleFlow.start(link_person_id=person_id)
    assert decode_flow(encode_flow(flow, _SECRET), _SECRET) == flow


def test_login_flow_has_no_person() -> None:
    flow = AppleFlow.start()
    decoded = decode_flow(encode_flow(flow, _SECRET), _SECRET)
    assert decoded is not None
    assert decoded.link_person_id is None


def test_flow_signed_with_another_secret_is_rejected() -> None:
    token = encode_flow(AppleFlow.start(), "y" * 32)
    assert decode_flow(token, _SECRET) is None


def test_session_token_is_not_a_flow() -> None:
    session = jwt.encode(
        {"sub": str(uuid.uuid4()), "exp": datetime.now(UTC) + timedelta(hours=1)},
        _SECRET,
        algorithm="HS256",
    )
    assert decode_flow(session, _SECRET) is None


def test_flows_get_fresh_state_and_nonce() -> None:
    a, b = AppleFlow.start(), AppleFlow.start()
    assert a.state != b.state
    assert a.nonce != b.nonce


# ── Authorize URL ──


def test_authorize_url_asks_for_a_code_with_no_scope() -> None:
    flow = AppleFlow.start()
    url = urlparse(_FakeApple("").client().authorize_url(flow))
    params = {k: v[0] for k, v in parse_qs(url.query).items()}

    assert f"{url.scheme}://{url.netloc}{url.path}" == f"{APPLE_ISSUER}/auth/authorize"
    assert params == {
        "client_id": _CLIENT_ID,
        "redirect_uri": "https://example.com/api/v1/auth/apple/callback",
        "response_type": "code",
        "response_mode": "query",
        "state": flow.state,
        "nonce": flow.nonce,
    }


# ── Code exchange ──


async def test_verify_code_returns_sub() -> None:
    apple = _FakeApple(_id_token())

    sub = await apple.client().verify_code("the-code", "the-nonce")

    assert sub == _SUB
    assert apple.token_form["code"] == ["the-code"]
    assert apple.token_form["grant_type"] == ["authorization_code"]


async def test_client_secret_is_a_short_lived_es256_jwt() -> None:
    apple = _FakeApple(_id_token())
    await apple.client().verify_code("the-code", "the-nonce")

    secret = apple.token_form["client_secret"][0]
    assert jwt.get_unverified_header(secret)["kid"] == "KEY1234567"
    claims = jwt.decode(
        secret,
        _EC_KEY.public_key(),
        algorithms=["ES256"],
        audience=APPLE_ISSUER,
    )
    assert claims["iss"] == "TEAM123456"
    assert claims["sub"] == _CLIENT_ID
    assert claims["exp"] - claims["iat"] <= 600


@pytest.mark.parametrize(
    "overrides",
    [
        {"nonce": "another-nonce"},
        {"aud": "com.someone.else"},
        {"iss": "https://evil.example"},
        {"exp": datetime.now(UTC) - timedelta(minutes=1)},
    ],
)
async def test_verify_code_rejects_bad_identity_token(
    overrides: dict[str, object],
) -> None:
    apple = _FakeApple(_id_token(**overrides))
    with pytest.raises(AuthenticationError):
        await apple.client().verify_code("the-code", "the-nonce")


async def test_verify_code_rejects_token_signed_by_unknown_key() -> None:
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    forged = jwt.encode(
        {"iss": APPLE_ISSUER, "aud": _CLIENT_ID, "sub": _SUB, "nonce": "the-nonce"},
        other,
        algorithm="RS256",
        headers={"kid": _KID},
    )
    with pytest.raises(AuthenticationError):
        await _FakeApple(forged).client().verify_code("the-code", "the-nonce")


async def test_verify_code_rejects_refused_code() -> None:
    apple = _FakeApple(_id_token(), token_status=400)
    with pytest.raises(AuthenticationError):
        await apple.client().verify_code("bad-code", "the-nonce")
