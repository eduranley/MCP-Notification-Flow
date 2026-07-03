import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import security
from app.models import RefreshToken


def create_refresh_token_record(
    *,
    session: Session,
    user_id: uuid.UUID,
    token_hash: str,
    expires_at: datetime,
) -> RefreshToken:
    db_token = RefreshToken(
        user_id=user_id,
        token_hash=token_hash,
        expires_at=expires_at,
    )
    session.add(db_token)
    session.commit()
    session.refresh(db_token)
    return db_token


def get_refresh_token_by_hash(
    *, session: Session, token_hash: str
) -> RefreshToken | None:
    return session.scalars(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    ).first()


def revoke_refresh_token(*, session: Session, db_token: RefreshToken) -> None:
    now = datetime.now(timezone.utc)
    if db_token.last_used_at is None:
        db_token.last_used_at = now
    db_token.revoked_at = now
    session.add(db_token)
    session.commit()


def revoke_all_user_refresh_tokens(*, session: Session, user_id: uuid.UUID) -> None:
    now = datetime.now(timezone.utc)
    session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    session.commit()


def rotate_refresh_token(
    *,
    session: Session,
    db_token: RefreshToken,
    expires_at: datetime,
) -> str:
    now = datetime.now(timezone.utc)
    db_token.last_used_at = now
    db_token.revoked_at = now
    session.add(db_token)

    new_plain = security.generate_refresh_token()
    session.add(
        RefreshToken(
            user_id=db_token.user_id,
            token_hash=security.hash_token(new_plain),
            expires_at=expires_at,
        )
    )
    session.commit()
    return new_plain
