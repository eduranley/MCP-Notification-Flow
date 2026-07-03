from datetime import datetime, timedelta, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from fastapi.responses import HTMLResponse
from fastapi.security import OAuth2PasswordRequestForm

from app import crud
from app.api.deps import CurrentUser, SessionDep, get_current_active_superuser
from app.core import security
from app.core.config import settings
from app.core.cookies import (
    REFRESH_TOKEN_COOKIE,
    clear_auth_cookies,
    set_auth_cookies,
)
from app.models import Message, NewPassword, User, UserPublic, UserUpdate
from app.utils import (
    generate_password_reset_token,
    generate_reset_password_email,
    send_email,
    verify_password_reset_token,
)

router = APIRouter(tags=["login"])


@router.post("/login/access-token", response_model=UserPublic)
def login_access_token(
    session: SessionDep,
    response: Response,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
) -> Any:
    """
    OAuth2 compatible login. Sets HttpOnly auth cookies; does not return tokens in body.
    """
    user = crud.authenticate(
        session=session, email=form_data.username, password=form_data.password
    )
    if not user:
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = security.create_access_token(
        user.id, expires_delta=access_token_expires
    )

    refresh_token_plain = security.generate_refresh_token()
    csrf_token = security.generate_csrf_token()
    refresh_expires_at = datetime.now(timezone.utc) + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )

    crud.create_refresh_token_record(
        session=session,
        user_id=user.id,
        token_hash=security.hash_token(refresh_token_plain),
        expires_at=refresh_expires_at,
    )

    set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=refresh_token_plain,
        csrf_token=csrf_token,
    )

    return UserPublic.model_validate(user)


@router.post("/login/refresh", response_model=UserPublic)
def refresh_access_token(
    session: SessionDep,
    response: Response,
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_TOKEN_COOKIE)] = None,
) -> Any:
    """
    Issue a new access token from the refresh_token cookie.
    Rotates the refresh token; revokes all sessions on reuse of a revoked token.
    """
    if not refresh_token:
        raise HTTPException(status_code=401, detail="Refresh token missing")

    token_hash = security.hash_token(refresh_token)
    db_token = crud.get_refresh_token_by_hash(session=session, token_hash=token_hash)

    if db_token is None:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    if db_token.revoked_at is not None:
        crud.revoke_all_user_refresh_tokens(session=session, user_id=db_token.user_id)
        clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Refresh token revoked")

    now = datetime.now(timezone.utc)
    expires_at = db_token.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if expires_at < now:
        crud.revoke_refresh_token(session=session, db_token=db_token)
        clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Refresh token expired")

    user = session.get(User, db_token.user_id)
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    if not user.is_active:
        crud.revoke_all_user_refresh_tokens(session=session, user_id=user.id)
        clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Inactive user")

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = security.create_access_token(
        user.id, expires_delta=access_token_expires
    )

    new_refresh_expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    new_refresh_token = crud.rotate_refresh_token(
        session=session,
        db_token=db_token,
        expires_at=new_refresh_expires_at,
    )
    csrf_token = security.generate_csrf_token()

    set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=new_refresh_token,
        csrf_token=csrf_token,
    )

    return UserPublic.model_validate(user)


@router.post("/login/logout", response_model=Message)
def logout(
    session: SessionDep,
    response: Response,
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_TOKEN_COOKIE)] = None,
) -> Message:
    """
    Revoke the current refresh token and clear auth cookies.
    """
    if refresh_token:
        token_hash = security.hash_token(refresh_token)
        db_token = crud.get_refresh_token_by_hash(session=session, token_hash=token_hash)
        if db_token is not None and db_token.revoked_at is None:
            crud.revoke_refresh_token(session=session, db_token=db_token)

    clear_auth_cookies(response)
    return Message(message="Logged out successfully")


@router.post("/login/test-token", response_model=UserPublic)
def test_token(current_user: CurrentUser) -> Any:
    """
    Test access token
    """
    return current_user

@router.post("/password-recovery/{email}")
def recover_password(email: str, session: SessionDep) -> Message:
    """
    Password Recovery
    """
    user = crud.get_user_by_email(session=session, email=email)

    # Always return the same response to prevent email enumeration attacks.
    # Only send email if user actually exists.
    if user:
        password_reset_token = generate_password_reset_token(email=email)
        email_data = generate_reset_password_email(
            email_to=user.email, email=email, token=password_reset_token
        )
        send_email(
            email_to=user.email,
            subject=email_data.subject,
            html_content=email_data.html_content,
        )
    return Message(
        message="If that email is registered, we sent a password recovery link"
    )


@router.post("/reset-password/")
def reset_password(session: SessionDep, body: NewPassword) -> Message:
    """
    Reset password
    """
    email = verify_password_reset_token(token=body.token)

    if not email:
        raise HTTPException(status_code=400, detail="Invalid token")
    user = crud.get_user_by_email(session=session, email=email)
    if not user:
        # Don't reveal that the user doesn't exist - use same error as invalid token
        raise HTTPException(status_code=400, detail="Invalid token")
    elif not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    user_in_update = UserUpdate(password=body.new_password)
    crud.update_user(
        session=session,
        db_user=user,
        user_in=user_in_update,
    )
    return Message(message="Password updated successfully")


@router.post(
    "/password-recovery-html-content/{email}",
    dependencies=[Depends(get_current_active_superuser)],
    response_class=HTMLResponse,
)
def recover_password_html_content(email: str, session: SessionDep) -> Any:
    """
    HTML Content for Password Recovery
    """
    user = crud.get_user_by_email(session=session, email=email)

    if not user:
        raise HTTPException(
            status_code=404,
            detail="The user with this username does not exist in the system.",
        )
    password_reset_token = generate_password_reset_token(email=email)
    email_data = generate_reset_password_email(
        email_to=user.email, email=email, token=password_reset_token
    )

    return HTMLResponse(
        content=email_data.html_content, headers={"subject:": email_data.subject}
    )
