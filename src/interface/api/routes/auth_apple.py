from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from src.application.runner import execute_use_case
from src.application.use_cases.auth.apple_id import (
    AppleLoginCommand,
    AppleLoginUseCase,
    LinkAppleIdCommand,
    link_apple_id,
)
from src.config.settings import get_settings
from src.domain.entities.person import Person
from src.domain.exceptions import AuthenticationError, DuplicateError
from src.infrastructure.auth.apple import (
    AppleFlow,
    AppleSignIn,
    decode_flow,
    encode_flow,
)
from src.interface.api.dependencies import get_apple_sign_in, get_current_user
from src.interface.api.routes.auth import make_token_factory, set_session_cookie
from src.interface.api.schemas.persons import PersonResponse

router = APIRouter(prefix="/auth/apple", tags=["auth"])

_FLOW_COOKIE = "couplefins_apple_flow"
_FLOW_COOKIE_PATH = "/api/v1/auth/apple"
_SEE_OTHER = 303


def _start(apple: AppleSignIn, flow: AppleFlow) -> RedirectResponse:
    auth = get_settings().auth
    response = RedirectResponse(apple.authorize_url(flow), status_code=_SEE_OTHER)
    response.set_cookie(
        key=_FLOW_COOKIE,
        value=encode_flow(flow, auth.jwt_secret),
        httponly=True,
        secure=auth.cookie_secure,
        samesite="lax",
        max_age=600,
        path=_FLOW_COOKIE_PATH,
    )
    return response


async def _finish(request: Request, flow: AppleFlow, sub: str) -> RedirectResponse:
    """Log in or link with a verified Apple `sub`, and redirect back into the app."""
    if flow.link_person_id is None:
        auth = get_settings().auth
        result = await execute_use_case(
            lambda uow: AppleLoginUseCase(
                create_token=make_token_factory(auth)
            ).execute(AppleLoginCommand(apple_sub=sub), uow)
        )
        response = RedirectResponse("/", status_code=_SEE_OTHER)
        set_session_cookie(response, result.token, auth)
        return response

    # The person who started the link must still be the one logged in.
    current = await get_current_user(request)
    if current.id != flow.link_person_id:
        raise AuthenticationError("Session changed during Apple sign-in")
    command = LinkAppleIdCommand(person_id=current.id, apple_sub=sub)
    await execute_use_case(lambda uow: link_apple_id(command, uow))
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
    return _start(apple, AppleFlow.start())


@router.get("/link")
async def start_apple_link(
    current_user: Person = Depends(get_current_user),
    apple: AppleSignIn = Depends(get_apple_sign_in),
) -> RedirectResponse:
    return _start(apple, AppleFlow.start(link_person_id=current_user.id))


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
    current_user: Person = Depends(get_current_user),
) -> PersonResponse:
    command = LinkAppleIdCommand(person_id=current_user.id, apple_sub=None)
    person = await execute_use_case(lambda uow: link_apple_id(command, uow))
    return PersonResponse.from_domain(person)
