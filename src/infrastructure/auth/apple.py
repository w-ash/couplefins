"""Sign in with Apple: the authorize redirect, the code exchange, the flow state."""

from datetime import UTC, datetime, timedelta
import secrets
from urllib.parse import urlencode
from uuid import UUID

from attrs import define
import httpx
import jwt
from pydantic import BaseModel, ValidationError as PydanticValidationError

from src.config.settings import AppleConfig
from src.domain.exceptions import AuthenticationError

APPLE_ISSUER = "https://appleid.apple.com"
_AUTHORIZE_URL = f"{APPLE_ISSUER}/auth/authorize"
_TOKEN_URL = f"{APPLE_ISSUER}/auth/token"
_KEYS_URL = f"{APPLE_ISSUER}/auth/keys"
# Apple allows up to six months. A fresh short-lived secret per exchange means
# nothing ever needs rotating.
_CLIENT_SECRET_TTL = timedelta(minutes=5)
_HTTP_TIMEOUT_SECONDS = 10.0

_FLOW_AUDIENCE = "couplefins-apple-flow"
# Apple's authorization code is valid for five minutes; the flow may not outlive it
# by much.
_FLOW_TTL = timedelta(minutes=10)
_FAILURE = "Apple sign-in failed"


@define(frozen=True, slots=True)
class AppleFlow:
    """State that one Apple round trip carries in a signed cookie.

    `link_person_id` is set when a logged-in person links their Apple ID, and
    unset for a login.
    """

    state: str
    nonce: str
    link_person_id: UUID | None = None

    @classmethod
    def start(cls, link_person_id: UUID | None = None) -> AppleFlow:
        return cls(
            state=secrets.token_urlsafe(32),
            nonce=secrets.token_urlsafe(32),
            link_person_id=link_person_id,
        )


class _FlowClaims(BaseModel):
    state: str
    nonce: str
    link: str | None = None


class _TokenResponse(BaseModel):
    id_token: str


class _IdTokenClaims(BaseModel):
    sub: str
    nonce: str


def encode_flow(flow: AppleFlow, secret: str) -> str:
    claims = {
        "state": flow.state,
        "nonce": flow.nonce,
        "link": str(flow.link_person_id) if flow.link_person_id else None,
        "aud": _FLOW_AUDIENCE,
        "exp": datetime.now(UTC) + _FLOW_TTL,
    }
    return jwt.encode(claims, secret, algorithm="HS256")


def decode_flow(token: str, secret: str) -> AppleFlow | None:
    try:
        raw: object = jwt.decode(
            token, secret, algorithms=["HS256"], audience=_FLOW_AUDIENCE
        )
        claims = _FlowClaims.model_validate(raw)
        link = UUID(claims.link) if claims.link else None
    except jwt.InvalidTokenError, PydanticValidationError, ValueError:
        return None
    return AppleFlow(state=claims.state, nonce=claims.nonce, link_person_id=link)


class AppleSignIn:
    """Talks to Apple for one configured Services ID."""

    def __init__(
        self,
        config: AppleConfig,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._config = config
        self._transport = transport

    def authorize_url(self, flow: AppleFlow) -> str:
        # No scope: the app needs only `sub`, and Apple then allows
        # response_mode=query. The callback stays a top-level GET, so the
        # SameSite=Lax flow and session cookies arrive with it.
        query = urlencode({
            "client_id": self._config.client_id,
            "redirect_uri": self._config.redirect_uri,
            "response_type": "code",
            "response_mode": "query",
            "state": flow.state,
            "nonce": flow.nonce,
        })
        return f"{_AUTHORIZE_URL}?{query}"

    async def verify_code(self, code: str, nonce: str) -> str:
        """Exchange an authorization code and return the verified Apple `sub`.

        Raise AuthenticationError if Apple refuses the code or the identity
        token fails verification.
        """
        async with httpx.AsyncClient(
            transport=self._transport, timeout=_HTTP_TIMEOUT_SECONDS
        ) as http:
            try:
                token_response = await http.post(
                    _TOKEN_URL,
                    data={
                        "client_id": self._config.client_id,
                        "client_secret": self._client_secret(),
                        "code": code,
                        "grant_type": "authorization_code",
                        "redirect_uri": self._config.redirect_uri,
                    },
                )
                token_response.raise_for_status()
                keys_response = await http.get(_KEYS_URL)
                keys_response.raise_for_status()
            except httpx.HTTPError as exc:
                raise AuthenticationError(_FAILURE) from exc

        try:
            claims = self._verified_claims(token_response.text, keys_response.text)
        except (
            jwt.InvalidTokenError,
            jwt.PyJWKSetError,
            PydanticValidationError,
            StopIteration,
        ) as exc:
            raise AuthenticationError(_FAILURE) from exc

        if not secrets.compare_digest(claims.nonce, nonce):
            raise AuthenticationError(_FAILURE)
        return claims.sub

    def _verified_claims(self, token_body: str, keys_body: str) -> _IdTokenClaims:
        id_token = _TokenResponse.model_validate_json(token_body).id_token
        kid = jwt.get_unverified_header(id_token).get("kid")
        key_set = jwt.PyJWKSet.from_json(keys_body)
        signing_key = next(k for k in key_set.keys if k.key_id == kid)
        raw: object = jwt.decode(
            id_token,
            signing_key,
            algorithms=["RS256"],
            audience=self._config.client_id,
            issuer=APPLE_ISSUER,
        )
        return _IdTokenClaims.model_validate(raw)

    def _client_secret(self) -> str:
        now = datetime.now(UTC)
        return jwt.encode(
            {
                "iss": self._config.team_id,
                "iat": now,
                "exp": now + _CLIENT_SECRET_TTL,
                "aud": APPLE_ISSUER,
                "sub": self._config.client_id,
            },
            self._config.private_key,
            algorithm="ES256",
            headers={"kid": self._config.key_id},
        )
