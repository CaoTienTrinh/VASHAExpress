"""Quản lý engine và vòng đời session riêng cho Account Database và Operational Database."""
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import DatabaseSettings
from app.core.exceptions import AppError


class OperationalUnavailable(AppError):
    status_code = 503


def _create_engine(url: str):
    """Tạo engine kiểm tra kết nối trong pool trước khi sử dụng lại."""
    options = {"connect_timeout": 5} if url.startswith("postgresql") else {}
    return create_engine(url, pool_pre_ping=True, hide_parameters=True, connect_args=options)


settings = DatabaseSettings()
account_engine = _create_engine(settings.account_database_url)
AccountSessionLocal = sessionmaker(account_engine, autoflush=False, expire_on_commit=False)

operational_engine = (
    _create_engine(settings.operational_database_url) if settings.operational_database_url else None
)
OperationalSessionLocal = (
    sessionmaker(operational_engine, autoflush=False, expire_on_commit=False)
    if operational_engine is not None else None
)


def get_account_db() -> Iterator[Session]:
    """Cấp session Account cho dependency và đóng session khi kết thúc."""
    with AccountSessionLocal() as session:
        yield session


def get_operational_db() -> Iterator[Session]:
    """Cấp session Operational hoặc trả lỗi 503 nếu database chưa được cấu hình."""
    if OperationalSessionLocal is None:
        raise OperationalUnavailable("Operational Database chưa được cấu hình")
    with OperationalSessionLocal() as session:
        yield session
