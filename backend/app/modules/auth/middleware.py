from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from app.config import get_settings
from app.core.errors import error_body
from app.modules.auth.service import session_username

PUBLIC_PATHS = {
    "/api/v1/health",
    "/api/v1/ready",
    "/api/v1/health/ai",
    "/api/v1/auth/status",
    "/api/v1/auth/login",
}


class AuthenticationMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next) -> Response:
        settings = get_settings()
        if not settings.auth_enabled or request.method == "OPTIONS":
            return await call_next(request)
        if request.url.path in PUBLIC_PATHS:
            return await call_next(request)
        if not (
            request.url.path.startswith("/api/")
            or request.url.path.startswith("/synthetic-portal")
        ):
            return await call_next(request)
        token = request.cookies.get(settings.auth_cookie_name)
        username = session_username(token, settings)
        if username is None:
            return JSONResponse(
                status_code=401,
                content=error_body("AUTH_REQUIRED", "Sign in to continue."),
            )
        request.state.username = username
        return await call_next(request)
