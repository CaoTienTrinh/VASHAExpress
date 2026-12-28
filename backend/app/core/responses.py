"""Định nghĩa cấu trúc phản hồi chung để FastAPI áp dụng model đầu ra của route."""
from typing import Annotated, Any, Generic, TypeVar

from fastapi import Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .pagination import Page, PageParams

T = TypeVar("T")
# Dependency đọc và kiểm tra page, page_size theo PageParams.
Paging = Annotated[PageParams, Depends()]


class DataResponse(BaseModel, Generic[T]):
    data: T


class ApiResponse(DataResponse[T | None], Generic[T]):
    success: bool = True
    message: str
    data: T | None = None


# Phản hồi danh sách có items và thông tin phân trang trong data.
PageResponse = ApiResponse[Page[T]]


def ok(data: Any = None, message: str = "Thành công") -> dict:
    return {"success": True, "message": message, "data": data}


def error_response(status_code: int, message: str, data: Any = None) -> JSONResponse:
    """Tạo phản hồi HTTP với trạng thái lỗi và dữ liệu đã chuyển sang dạng JSON."""
    body = ApiResponse[Any](success=False, message=message, data=data)
    return JSONResponse(status_code=status_code, content=body.model_dump(mode="json"))
