import uuid

from sqlalchemy.orm import Session

from app import crud
from app.services.mcp.schemas import UserProfile


async def get_user_profile(*, session: Session, user_id: uuid.UUID) -> UserProfile:
    user = crud.get_user_by_id(session=session, user_id=user_id)
    if user is None:
        raise ValueError(f"User not found: {user_id}")

    return UserProfile(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        preferences={},
    )
