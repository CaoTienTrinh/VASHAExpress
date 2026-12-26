from fastapi import APIRouter
from sqlalchemy import text

from app.accounts.api.deps import DbSession
from app.core.logging import logger
from app.core.responses import ApiResponse, error_response, ok

router = APIRouter(tags=["Hệ thống"])


@router.get("/health", response_model=ApiResponse[dict])
def health(db: DbSession):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("health_check_failed")
        return error_response(503, "Hệ thống chưa sẵn sàng", {"database": "down"})
    return ok({"database": "up"}, "Hệ thống hoạt động bình thường")
