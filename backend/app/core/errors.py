"""Chuyển lỗi ứng dụng, lỗi HTTP và lỗi dữ liệu sang định dạng phản hồi chung."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException

from app.core.exceptions import AppError
from app.core.logging import logger
from app.core.responses import error_response


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError):
        return error_response(exc.status_code, exc.message, exc.data)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        """Trả 400 cho JSON lỗi cú pháp và 422 cho dữ liệu sai schema."""
        errors = exc.errors()
        if any(e["type"] == "json_invalid" for e in errors):
            return error_response(400, "JSON không hợp lệ")
        # Không trả lại giá trị đầu vào để tránh lộ mật khẩu
        details = [{"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in errors]
        return error_response(422, "Dữ liệu đầu vào không hợp lệ", details)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException):
        messages = {404: "Không tìm thấy tài nguyên", 405: "Phương thức không được hỗ trợ"}
        return error_response(exc.status_code, messages.get(exc.status_code, "Request không hợp lệ"))

    @app.exception_handler(IntegrityError)
    async def integrity_error(_: Request, exc: IntegrityError):
        """Ghi loại lỗi ràng buộc database và trả phản hồi xung đột 409."""
        logger.warning("integrity_error: %s", type(exc.orig).__name__)
        return error_response(409, "Dữ liệu bị xung đột")
