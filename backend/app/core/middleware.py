"""Cấu hình CORS, kiểm tra Origin và ghi nhật ký request."""
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.logging import logger
from app.core.responses import error_response

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def register_middleware(app: FastAPI) -> None:
    origins = get_settings().allowed_origins

    # Middleware khai báo sau sẽ bọc ngoài: CORS > logging > kiểm tra Origin
    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        """Kiểm tra Origin của các request ngoài nhóm phương thức an toàn."""
        if request.method not in SAFE_METHODS and request.headers.get("origin") not in origins:
            return error_response(403, "Origin không được phép")
        return await call_next(request)

    @app.middleware("http")
    async def log_request(request: Request, call_next):
        """Gắn mã truy vết và ghi thời gian xử lý cho mỗi request."""
        request_id = uuid.uuid4().hex[:12]
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("unhandled_error request_id=%s", request_id)
            response = error_response(500, "Lỗi hệ thống, vui lòng thử lại sau")
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "request_id=%s %s %s status=%s duration_ms=%.1f",
            request_id, request.method, request.url.path, response.status_code,
            (time.perf_counter() - start) * 1000,
        )
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )
