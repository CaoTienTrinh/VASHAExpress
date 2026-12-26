from functools import lru_cache

from pydantic import Field, model_validator
from sqlalchemy import URL
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore",
                                      hide_input_in_errors=True)

    database_url: str = Field(default="", repr=False)
    db_host: str = Field(default="127.0.0.1", min_length=1)
    db_port: int = Field(default=5432, ge=1, le=65535)
    db_name: str = ""
    db_username: str = ""
    db_password: str = Field(default="", repr=False)
    jwt_secret: str = Field(min_length=32, repr=False)
    cookie_secure: bool = False
    allowed_origins: list[str] = ["http://127.0.0.1:8000", "http://localhost:8000"]
    seed_admin_username: str = "admin"
    seed_admin_password: str | None = Field(default=None, repr=False)

    @model_validator(mode="after")
    def build_database_url(self):
        if self.database_url:
            return self
        if not (self.db_name.strip() and self.db_username.strip() and self.db_password):
            raise ValueError("Accounts requires DB_NAME, DB_USERNAME and DB_PASSWORD")
        url = URL.create(
            "postgresql+psycopg",
            username=self.db_username,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )
        self.database_url = url.render_as_string(hide_password=False)
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
