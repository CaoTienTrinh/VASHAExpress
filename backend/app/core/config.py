from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str
    jwt_secret: str = Field(min_length=32)
    cookie_secure: bool = False
    allowed_origins: list[str] = ["http://127.0.0.1:8000", "http://localhost:8000"]
    seed_admin_username: str = "admin"
    seed_admin_password: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
