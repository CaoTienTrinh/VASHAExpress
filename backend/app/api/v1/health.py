"""Báo trạng thái kết nối của Account Database và Operational Database."""
from fastapi import APIRouter
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.logging import logger
from app.core.responses import ApiResponse, error_response, ok
from app.db import session

router = APIRouter(tags=["Hệ thống"])


def _check_database(name: str, engine: Engine | None) -> str:
    """Phân biệt kết nối hoạt động, kết nối lỗi và database chưa được cấu hình."""
    if engine is None:
        return "not_configured"
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.warning("health_check_failed database=%s error=%s", name, type(exc).__name__)
        return "down"
    return "up"


@router.get("/health", response_model=ApiResponse[dict])
def health():
    """Trả HTTP 503 khi có database đã cấu hình nhưng không kết nối được."""
    databases = {
        "account": _check_database("account", session.account_engine),
        "operational": _check_database("operational", session.operational_engine),
    }
    data = {"databases": databases}
    if "down" in databases.values():
        return error_response(503, "Một số kết nối database không khả dụng", data)
    return ok(data, "Hệ thống hoạt động bình thường")
