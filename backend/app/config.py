from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ENV: str = "development"
    DATABASE_URL: str = "sqlite:///./docchase.db"

    SECRET_KEY: str = "dev-only-insecure-secret-key-change-in-production-32chars"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440
    ENCRYPTION_KEY: str = ""

    MOCK_EXTRACTION: bool = True
    STORAGE_BACKEND: str = "local"
    LOCAL_STORAGE_DIR: str = "./local_storage"

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"

    R2_ENDPOINT_URL: str = ""
    R2_ACCESS_KEY_ID: str = ""
    R2_SECRET_ACCESS_KEY: str = ""
    R2_BUCKET_NAME: str = "docchase-invoices"
    PRESIGNED_URL_EXPIRE_SECONDS: int = 900

    REDIS_URL: str = "redis://localhost:6379/0"

    META_APP_SECRET: str = ""
    META_VERIFY_TOKEN: str = "docchase-verify-token"
    META_GRAPH_API_VERSION: str = "v21.0"

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
