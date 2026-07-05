from fastapi import APIRouter

from app.api.routes.login import router as login_router
from app.api.routes.internal_kafka import router as internal_kafka_router
from app.api.routes.notifications import router as notifications_router
from app.api.routes.users import router as users_router

api_router = APIRouter()
api_router.include_router(login_router)
api_router.include_router(users_router)
api_router.include_router(notifications_router)
api_router.include_router(internal_kafka_router)
