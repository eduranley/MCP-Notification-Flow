import secrets

from fastapi import Cookie, Header, HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from app.core.config import settings
from app.core.cookies import CSRF_TOKEN_COOKIE

CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})


def _is_csrf_exempt(path: str) -> bool:
    prefix = settings.API_V1_STR
    if path in {f"{prefix}/login/access-token", "/health"}:
        return True
    if path == f"{prefix}/users/signup":
        return True
    if path.startswith(f"{prefix}/password-recovery"):
        return True
    if path.rstrip("/") == f"{prefix}/reset-password":
        return True
    if path.startswith(f"{prefix}/internal/kafka"):
        return True
    return False


def validate_csrf_tokens(*, cookie_token: str | None, header_token: str | None) -> None:
    if not cookie_token or not header_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token missing",
        )
    if not secrets.compare_digest(cookie_token, header_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token invalid",
        )


def verify_csrf_token(
    csrf_token: str | None = Cookie(default=None, alias=CSRF_TOKEN_COOKIE),
    x_csrf_token: str | None = Header(default=None, alias=CSRF_HEADER),
) -> None:
    validate_csrf_tokens(cookie_token=csrf_token, header_token=x_csrf_token)


class CSRFMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if request.method in SAFE_METHODS or _is_csrf_exempt(request.url.path):
            return await call_next(request)

        cookie_token = request.cookies.get(CSRF_TOKEN_COOKIE)
        header_token = request.headers.get(CSRF_HEADER)

        try:
            validate_csrf_tokens(
                cookie_token=cookie_token,
                header_token=header_token,
            )
        except HTTPException as exc:
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail},
            )

        return await call_next(request)
