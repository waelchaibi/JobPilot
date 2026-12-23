from fastapi import APIRouter, Request, Response

from app.config import get_settings
from app.modules.auth.schemas import AuthStatus, LoginRequest
from app.modules.auth.service import authenticate, session_username

router = APIRouter()


def _cookie_kwargs() -> dict:
    settings = get_settings()
    return {
        "key": settings.auth_cookie_name,
        "httponly": True,
        "secure": settings.cookie_secure,
        "samesite": "lax",
        "path": "/",
        "max_age": settings.auth_session_hours * 3600,
    }


@router.get("/auth/status", response_model=AuthStatus)
def auth_status(request: Request) -> AuthStatus:
    settings = get_settings()
    if not settings.auth_enabled:
        return AuthStatus(auth_required=False, authenticated=True, username=None)
    username = session_username(request.cookies.get(settings.auth_cookie_name), settings)
    return AuthStatus(
        auth_required=True,
        authenticated=username is not None,
        username=username,
    )


@router.post("/auth/login", response_model=AuthStatus)
def login(payload: LoginRequest, request: Request, response: Response) -> AuthStatus:
    settings = get_settings()
    if not settings.auth_enabled:
        return AuthStatus(auth_required=False, authenticated=True, username=None)
    client_key = request.client.host if request.client else "unknown"
    token = authenticate(payload.username, payload.password, client_key, settings)
    response.set_cookie(value=token, **_cookie_kwargs())
    return AuthStatus(auth_required=True, authenticated=True, username=settings.auth_username)


@router.post("/auth/logout", response_model=AuthStatus)
def logout(response: Response) -> AuthStatus:
    settings = get_settings()
    response.delete_cookie(
        key=settings.auth_cookie_name,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    if not settings.auth_enabled:
        return AuthStatus(auth_required=False, authenticated=True, username=None)
    return AuthStatus(auth_required=True, authenticated=False, username=None)
