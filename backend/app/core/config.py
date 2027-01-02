"""Đọc cấu hình ứng dụng và kiểm tra URL của hai database."""
from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, make_url
from sqlalchemy.exc import ArgumentError


def build_database_url(
    prefix: str, raw_url: str, host: str, port: int, name: str, username: str, password: str,
) -> URL:
    """Ưu tiên URL đầy đủ khi được cung cấp, nếu thiếu thì ghép từ các trường kết nối."""
    if raw_url:
        try:
            url = make_url(raw_url)
        except (ArgumentError, ValueError) as exc:
            raise ValueError(f"{prefix}_DATABASE_URL không hợp lệ") from exc
        if url.drivername == "sqlite":  # Kiểm thử trong bộ nhớ
            return url
        if url.drivername not in {"postgresql", "postgresql+psycopg"} or not url.database:
            raise ValueError(f"{prefix}_DATABASE_URL cần chỉ định database PostgreSQL")
        if url.port is not None and not 1 <= url.port <= 65535:
            raise ValueError(f"Cổng trong {prefix}_DATABASE_URL không hợp lệ")
        return url.set(drivername="postgresql+psycopg")

    if not (host.strip() and name.strip() and username.strip() and password):
        raise ValueError(f"Cần cấu hình đầy đủ {prefix}_DB_HOST, NAME, USERNAME và PASSWORD")
    return URL.create(
        "postgresql+psycopg", username=username.strip(), password=password,
        host=host.strip(), port=port, database=name.strip(),
    )


def database_target(url: URL) -> tuple:
    """Xác định đích kết nối để so sánh hai URL dù thông tin đăng nhập khác nhau."""
    # Hai tài khoản PostgreSQL khác nhau vẫn có thể kết nối cùng database.
    host = url.query.get("host", url.host) or ""
    port = url.query.get("port", url.port) or 5432
    database = url.query.get("dbname", url.database)
    return url.get_backend_name(), str(host).lower(), str(port), database


class EnvironmentSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore",
                                      hide_input_in_errors=True)


class OperationalSettings(EnvironmentSettings):
    """Cấu hình riêng cho loader, không yêu cầu Account hay khóa JWT."""

    operational_database_url: str = Field(default="", repr=False)
    operational_db_host: str = "127.0.0.1"
    operational_db_port: int = Field(default=5432, ge=1, le=65535)
    operational_db_name: str = "vashaexpress_operational"
    operational_db_username: str = ""
    operational_db_password: str = Field(default="", repr=False)

    @model_validator(mode="after")
    def normalize_operational_url(self):
        if self.operational_database_url or self.operational_db_username or self.operational_db_password:
            operational = build_database_url(
                "OPERATIONAL", self.operational_database_url, self.operational_db_host,
                self.operational_db_port, self.operational_db_name, self.operational_db_username,
                self.operational_db_password,
            )
            self.operational_database_url = operational.render_as_string(hide_password=False)
        return self


class DatabaseSettings(OperationalSettings):
    """Cấu hình kết nối cho API, Alembic và seed. Chỉ Account là bắt buộc."""

    account_database_url: str = Field(default="", repr=False)
    account_db_host: str = "127.0.0.1"
    account_db_port: int = Field(default=5432, ge=1, le=65535)
    account_db_name: str = "vashaexpress_account"
    account_db_username: str = ""
    account_db_password: str = Field(default="", repr=False)

    @model_validator(mode="after")
    def build_database_urls(self):
        """Chuẩn hóa URL Account và kiểm tra Operational dùng database riêng nếu được cấu hình."""
        account = build_database_url(
            "ACCOUNT", self.account_database_url, self.account_db_host, self.account_db_port,
            self.account_db_name, self.account_db_username, self.account_db_password,
        )
        self.account_database_url = account.render_as_string(hide_password=False)
        if self.operational_database_url:
            if database_target(account) == database_target(make_url(self.operational_database_url)):
                raise ValueError("Account và Operational phải sử dụng hai database riêng biệt")
        return self


class SeedSettings(EnvironmentSettings):
    """Thông tin tạo quản trị viên ứng dụng lần đầu."""

    seed_admin_username: str = "admin"
    seed_admin_password: str | None = Field(default=None, repr=False)


class Settings(DatabaseSettings, SeedSettings):
    """FastAPI luôn yêu cầu khóa JWT hợp lệ."""

    jwt_secret: str = Field(min_length=32, repr=False)
    cookie_secure: bool = False
    allowed_origins: list[str] = ["http://127.0.0.1:8000", "http://localhost:8000"]


@lru_cache
def get_settings() -> Settings:
    """Dùng lại cùng một đối tượng cấu hình trong tiến trình."""
    return Settings()
