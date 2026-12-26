"""Response models for controllers. FastAPI applies the route's output DTO."""
from typing import Annotated, Any, Generic, TypeVar

from fastapi import Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .pagination import Page, PageParams

T = TypeVar("T")
Paging = Annotated[PageParams, Depends()]


class DataResponse(BaseModel, Generic[T]):
    data: T


class ApiResponse(DataResponse[T | None], Generic[T]):
    success: bool = True
    message: str
    data: T | None = None


PageResponse = ApiResponse[Page[T]]


def ok(data: Any = None, message: str = "Thành công") -> dict:
    return {"success": True, "message": message, "data": data}


def error_response(status_code: int, message: str, data: Any = None) -> JSONResponse:
    body = ApiResponse[Any](success=False, message=message, data=data)
    return JSONResponse(status_code=status_code, content=body.model_dump(mode="json"))
