from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse

from src.application.runner import PASSWORDS, execute_use_case
from src.application.use_cases.auth import apple_login, confirm_password, link_apple_id
from src.config.settings import get_settings
from src.domain.exceptions import AuthenticationError, DuplicateError
from src.infrastructure.auth.apple import (
    AppleFlow,
    AppleSignIn,
    decode_flow,
    encode_flow,
)
from src.interface.api.dependencies import (
    CurrentUser,
    get_apple_sign_in,
    get_current_user,
)
from src.interface.api.known_device import device_of
from src.interface.api.rate_limit import client_address
from src.interface.api.routes.auth import Limiter, logged_in, make_token_factory
from src.interface.api.schemas.auth import AppleLinkStart, ConfirmPasswordRequest
from src.interface.api.schemas.persons import PersonResponse

router = APIRouter(prefix="/auth/apple", tags=["auth"])

_FLOW_COOKIE = "couplefins_apple_flow"
_FLOW_COOKIE_PATH = "/api/v1/auth/apple"
_SEE_OTHER = 303


def _hold_flow(response: Response, flow: AppleFlow) -> None:
    """Keep the flow in a short-lived cookie the callback checks."""
    auth = get_settings().auth
    response.set_cookie(
        key=_FLOW_COOKIE,
        value=encode_flow(flow, auth.jwt_secret),
        httponly=True,
        secure=auth.cookie_secure,
        samesite="lax",
        max_age=600,
        path=_FLOW_COOKIE_PATH,
    )


async def _finish(request: Request, flow: AppleFlow, sub: str) -> RedirectResponse:
    """Log in or link with a verified Apple `sub`, and redirect back into the app."""
    if flow.link_person_id is None:
        config = get_settings().auth
        result = await execute_use_case(
            apple_login, sub, create_token=make_token_factory(config)
        )
        response = RedirectResponse("/", status_code=_SEE_OTHER)
        logged_in(result, response, config, device_of(request, result.person))
        return response

    # The person who started the link must still be the one logged in.
    current = await get_current_user(request)
    if current.id != flow.link_person_id:
        raise AuthenticationError("Session changed during Apple sign-in")
    await execute_use_case(link_apple_id, current.id, sub)
    return RedirectResponse("/account?apple=linked", status_code=_SEE_OTHER)


async def _callback(
    request: Request, apple: AppleSignIn, code: str | None, state: str | None
) -> RedirectResponse:
    token = request.cookies.get(_FLOW_COOKIE)
    flow = decode_flow(token, get_settings().auth.jwt_secret) if token else None
    linking = flow is not None and flow.link_person_id is not None
    failure_path = "/account" if linking else "/"
    if flow is None or code is None or state != flow.state:
        # No code means the person cancelled at Apple; say nothing.
        reason = "failed" if code else "cancelled"
        return RedirectResponse(f"{failure_path}?apple={reason}", _SEE_OTHER)
    try:
        sub = await apple.verify_code(code, flow.nonce)
        return await _finish(request, flow, sub)
    except DuplicateError:
        return RedirectResponse(f"{failure_path}?apple=taken", _SEE_OTHER)
    except AuthenticationError:
        reason = "failed" if linking else "not_linked"
        return RedirectResponse(f"{failure_path}?apple={reason}", _SEE_OTHER)


@router.get("/login")
async def start_apple_login(
    apple: AppleSignIn = Depends(get_apple_sign_in),
) -> RedirectResponse:
    flow = AppleFlow.start()
    response = RedirectResponse(apple.authorize_url(flow), status_code=_SEE_OTHER)
    _hold_flow(response, flow)
    return response


@router.post("/link")
async def start_apple_link(
    body: ConfirmPasswordRequest,
    current_user: CurrentUser,
    request: Request,
    response: Response,
    limiter: Limiter,
    apple: AppleSignIn = Depends(get_apple_sign_in),
) -> AppleLinkStart:
    """Start linking an Apple ID: a new way to sign in, so it takes the person's
    password, not only their session. Answer the Apple URL to open."""
    limiter.check(
        current_user.name, client_address(request), device_of(request, current_user)
    )
    await execute_use_case(
        confirm_password, current_user.id, body.current_password, passwords=PASSWORDS
    )
    flow = AppleFlow.start(link_person_id=current_user.id)
    _hold_flow(response, flow)
    return AppleLinkStart(url=apple.authorize_url(flow))


@router.get("/callback")
async def apple_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    apple: AppleSignIn = Depends(get_apple_sign_in),
) -> RedirectResponse:
    response = await _callback(request, apple, code, state)
    response.delete_cookie(_FLOW_COOKIE, path=_FLOW_COOKIE_PATH)
    return response


@router.delete("")
async def unlink_apple_id(
    current_user: CurrentUser,
) -> PersonResponse:
    person = await execute_use_case(link_apple_id, current_user.id, None)
    return PersonResponse.from_domain(person)
