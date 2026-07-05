import os
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_SECRET_KEY_BYTES = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "Notifications Flow"
    app_version: str = "0.1.0"
    PROJECT_NAME: str = "Notifications Flow"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 8000
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./app.db")

    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = "local-dev-secret-key-32-bytes-min!!"
    ENVIRONMENT: str = "local"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    FRONTEND_HOST: str = "http://127.0.0.1:5173"
    BACKEND_CORS_ORIGINS: str = ""
    SENTRY_DSN: str | None = None
    emails_enabled: bool = False

    OPENAI_API_KEY: str | None = None
    RAG_ENABLED: bool = False
    RAG_EMBEDDING_MODEL: str = "text-embedding-3-small"
    RAG_LLM_MODEL: str = "gpt-4o-mini"
    RAG_SIMILARITY_K: int = 3
    RAG_GENERIC_MIN_CONTENT_LENGTH: int = 40
    RATE_LIMIT_MAX_RETRIES: int = 5
    RATE_LIMIT_WINDOW_MINUTES: int = 60

    KAFKA_ENABLED: bool = False
    KAFKA_IN_MEMORY: bool = False
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:19092"
    KAFKA_TOPIC_CREATED: str = "notifications.created"
    KAFKA_TOPIC_SENT: str = "notifications.sent"
    KAFKA_TOPIC_FAILED: str = "notifications.failed"
    KAFKA_TOPIC_RETRY: str = "notifications.retry"
    KAFKA_TOPIC_DLQ: str = "notifications.dlq"
    KAFKA_CONSUMER_GROUP: str = "notification-workers"
    KAFKA_FAILED_BRIDGE_GROUP: str = "n8n-retry-bridge"
    KAFKA_MAX_DISPATCH_RETRIES: int = 3
    KAFKA_INTERNAL_API_KEY: str = ""
    N8N_FAILED_WEBHOOK_URL: str = ""

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")

    @model_validator(mode="after")
    def validate_secret_key_length(self) -> "Settings":
        if self.ENVIRONMENT != "local" and len(self.SECRET_KEY.encode()) < MIN_SECRET_KEY_BYTES:
            raise ValueError(
                f"SECRET_KEY must be at least {MIN_SECRET_KEY_BYTES} bytes "
                f"when ENVIRONMENT is not 'local'"
            )
        return self

    @property
    def all_cors_origins(self) -> list[str]:
        if self.BACKEND_CORS_ORIGINS:
            return [
                origin.strip().rstrip("/")
                for origin in self.BACKEND_CORS_ORIGINS.split(",")
                if origin.strip()
            ]
        return self._default_cors_origins()

    @property
    def cookie_secure(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def cookie_samesite(self) -> Literal["lax", "none"]:
        # local/development: Lax + Secure=false; production: None + Secure (cross-site)
        return "none" if self.cookie_secure else "lax"

    def _default_cors_origins(self) -> list[str]:
        frontend = self.FRONTEND_HOST.rstrip("/")
        origins = {frontend}
        if "localhost" in frontend:
            origins.add(frontend.replace("localhost", "127.0.0.1"))
        elif "127.0.0.1" in frontend:
            origins.add(frontend.replace("127.0.0.1", "localhost"))
        return sorted(origins)


settings = Settings()
