import sentry_sdk
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.routing import APIRoute
from starlette.middleware.cors import CORSMiddleware

from app.api.main import api_router
from app.core.config import settings
from app.middleware.csrf import CSRFMiddleware
from app.services.kafka import init_messaging, reset_messaging, shutdown_messaging


def custom_generate_unique_id(route: APIRoute) -> str:
    return f"{route.tags[0]}-{route.name}"


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.KAFKA_ENABLED or settings.KAFKA_IN_MEMORY:
        await init_messaging()
    try:
        yield
    finally:
        if settings.KAFKA_ENABLED or settings.KAFKA_IN_MEMORY:
            await shutdown_messaging()
            reset_messaging()


if settings.SENTRY_DSN and settings.ENVIRONMENT != "local":
    sentry_sdk.init(dsn=str(settings.SENTRY_DSN), enable_tracing=True)

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    generate_unique_id=custom_generate_unique_id,
    lifespan=lifespan,
)

if "*" in settings.all_cors_origins:
    raise ValueError(
        "CORS allow_origins cannot include '*' when allow_credentials=True"
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.all_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-CSRF-Token"],
)

app.add_middleware(CSRFMiddleware)


@app.get("/health")
def health():
    return {"status": "ok"}


app.include_router(api_router, prefix=settings.API_V1_STR)
