from typing import Any, Literal

from fastapi import Response

from app.core.config import settings

ACCESS_TOKEN_COOKIE = "access_token"
REFRESH_TOKEN_COOKIE = "refresh_token"
CSRF_TOKEN_COOKIE = "csrf_token"


def refresh_token_cookie_path() -> str:
    return f"{settings.API_V1_STR}/login"


def _cookie_params() -> dict[str, Any]:
    return {
        "secure": settings.cookie_secure,
        "samesite": settings.cookie_samesite,
    }


def set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str,
    csrf_token: str,
) -> None:
    params = _cookie_params()
    secure: bool = params["secure"]
    samesite: Literal["lax", "strict", "none"] = params["samesite"]

    access_max_age = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    refresh_max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60

    response.set_cookie(
        key=ACCESS_TOKEN_COOKIE,
        value=access_token,
        httponly=True,
        max_age=access_max_age,
        path="/",
        secure=secure,
        samesite=samesite,
    )
    response.set_cookie(
        key=REFRESH_TOKEN_COOKIE,
        value=refresh_token,
        httponly=True,
        max_age=refresh_max_age,
        path=refresh_token_cookie_path(),
        secure=secure,
        samesite=samesite,
    )
    response.set_cookie(
        key=CSRF_TOKEN_COOKIE,
        value=csrf_token,
        httponly=False,
        max_age=refresh_max_age,
        path="/",
        secure=secure,
        samesite=samesite,
    )


def clear_auth_cookies(response: Response) -> None:
    params = _cookie_params()
    secure: bool = params["secure"]
    samesite: Literal["lax", "strict", "none"] = params["samesite"]

    response.delete_cookie(
        key=ACCESS_TOKEN_COOKIE,
        path="/",
        secure=secure,
        samesite=samesite,
    )
    response.delete_cookie(
        key=REFRESH_TOKEN_COOKIE,
        path=refresh_token_cookie_path(),
        secure=secure,
        samesite=samesite,
    )
    response.delete_cookie(
        key=CSRF_TOKEN_COOKIE,
        path="/",
        secure=secure,
        samesite=samesite,
    )
