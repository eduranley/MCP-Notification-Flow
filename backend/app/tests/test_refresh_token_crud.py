from datetime import datetime, timedelta, timezone

from app import crud
from app.core import security


def test_create_refresh_token_record(db_session, test_user):
    plain = security.generate_refresh_token()
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)

    record = crud.create_refresh_token_record(
        session=db_session,
        user_id=test_user.id,
        token_hash=security.hash_token(plain),
        expires_at=expires_at,
    )

    assert record.user_id == test_user.id
    assert record.token_hash == security.hash_token(plain)
    assert record.revoked_at is None
    assert record.expires_at.replace(tzinfo=timezone.utc) == expires_at


def test_rotate_refresh_token_revokes_previous(db_session, test_user):
    plain = security.generate_refresh_token()
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    db_token = crud.create_refresh_token_record(
        session=db_session,
        user_id=test_user.id,
        token_hash=security.hash_token(plain),
        expires_at=expires_at,
    )

    new_plain = crud.rotate_refresh_token(
        session=db_session,
        db_token=db_token,
        expires_at=expires_at + timedelta(days=7),
    )

    db_session.refresh(db_token)
    assert db_token.revoked_at is not None
    assert db_token.last_used_at is not None
    assert new_plain != plain

    new_record = crud.get_refresh_token_by_hash(
        session=db_session,
        token_hash=security.hash_token(new_plain),
    )
    assert new_record is not None
    assert new_record.revoked_at is None
