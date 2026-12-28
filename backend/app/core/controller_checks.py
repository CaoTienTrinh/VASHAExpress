"""Cung cấp bộ kiểm tra quy ước khai báo phản hồi và phân trang của FastAPI."""
import inspect
from collections.abc import Sequence
from types import UnionType
from typing import Union, get_args, get_origin

from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute

from .pagination import Page, PageParams
from .responses import ApiResponse, DataResponse

# Danh sách tra cứu cho bộ chọn quyền có thể trả mảng ngắn trực tiếp.
LOOKUPS = {
    "app.accounts.api.v1.roles.list_roles",
    "app.accounts.api.v1.roles.list_permissions",
    "app.accounts.api.v1.roles.role_permissions",
}
# Các route báo cáo này có thể dùng DataResponse nếu thuộc router phân tích.
REPORTS = {
    "time-trend", "regions", "couriers", "delivery-duration",
    "pickup-duration", "pickup-sla", "spatial-density", "compare-modes",
}


def routes(router: APIRouter):
    """Duyệt cả router lồng nhau để lấy các route cần kiểm tra."""
    for route in router.routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router"):
            # FastAPI 0.168 retains nested routers instead of copying each route.
            yield from routes(route.original_router)


def subclass(model, base):
    return isinstance(model, type) and issubclass(model, base)


def check_route(route: APIRoute) -> list[str]:
    """Kiểm tra model phản hồi và khai báo phân trang, trả danh sách lỗi kèm vị trí endpoint."""
    endpoint = inspect.unwrap(route.endpoint)
    name = f"{endpoint.__module__}.{endpoint.__qualname__}"
    model = route.response_model
    if route.methods == {"GET"}:
        if route.path == "/health" and name == "app.main.create_app.<locals>.health":
            return []
        if (endpoint.__module__ == "app.analytics.router"
                and route.path.removeprefix("/api/v1/analytics/") in REPORTS
                and subclass(model, DataResponse)):
            return []

    wrapped = subclass(model, ApiResponse) and model is not ApiResponse
    payload = model.model_fields["data"].annotation if wrapped else model
    types = get_args(payload) if get_origin(payload) in (Union, UnionType) else (payload,)
    paged = any(subclass(t, Page) for t in types)
    collection = any((get_origin(t) or t) in (list, tuple, set, Sequence) for t in types)
    paging = any(dep.call is PageParams and dep.name for dep in route.dependant.dependencies)
    manual = any(param.name in {"page", "page_size"} for param in route.dependant.query_params)
    listing = ("GET" in route.methods and name not in LOOKUPS and
               (collection or endpoint.__name__.startswith(("list_", "search_"))))
    # Xét cả kiểu dữ liệu trả về và cách endpoint khai báo tham số phân trang.
    needs_page = paged or paging or manual or listing

    errors = []
    if not wrapped:
        hint = "PageResponse[ItemOut]" if needs_page else "ApiResponse[ItemOut]"
        errors.append(f"API001 Thiếu ApiResponse. Dùng response_model={hint}.")
    if needs_page and not (wrapped and paged):
        errors.append("API002 Danh sách cần response_model=PageResponse[ItemOut].")
    if needs_page and (not paging or manual):
        errors.append("API003 Dùng params: Paging trong controller, bỏ page/page_size khai báo riêng.")
    if not errors:
        return []
    code = endpoint.__code__
    location = f"{code.co_filename}:{code.co_firstlineno}"
    label = f"{','.join(sorted(route.methods))} {route.path} ({endpoint.__name__})"
    return [f"{location} {label} — {error}" for error in errors]


def validate_controllers(app: FastAPI) -> None:
    """Kiểm tra toàn bộ route khi được gọi và gom các vi phạm thành một lỗi."""
    errors = [error for route in routes(app.router) for error in check_route(route)]
    if errors:
        raise RuntimeError(
            "Controller không đúng quy ước:\n" + "\n".join(errors)
            + "\nImport từ app.core.responses: ApiResponse, PageResponse, Paging, ok."
        )
