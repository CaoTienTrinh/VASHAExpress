"""Cung cấp API hồ sơ cá nhân, đổi mật khẩu và quản trị tài khoản."""
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.cookies import clear_auth_cookies
from app.api.deps import CurrentUser, AccountDbSession, require_admin_permission
from app.core import constants as c
from app.core.responses import ApiResponse, ok
from app.models import User
from app.schemas.auth import ChangePasswordRequest
from app.schemas.user import (ProfileOut, UserCreate, UserDetail, UserPage,
                              UserStatusUpdate, UserUpdate)
from app.services import auth_service, user_service

router = APIRouter(prefix="/users", tags=["Tài khoản"])


# /me phải khai báo trước /{user_id}
@router.get("/me", response_model=ApiResponse[ProfileOut])
def my_profile(user: CurrentUser):
    return ok(user)


@router.patch("/me/password", response_model=ApiResponse[None])
def change_password(body: ChangePasswordRequest, response: Response, db: AccountDbSession, user: CurrentUser):
    """Xóa cookie xác thực sau khi đổi mật khẩu để người dùng đăng nhập lại."""
    auth_service.change_password(db, user.id, body.current_password, body.new_password)
    clear_auth_cookies(response)
    return ok(message="Đổi mật khẩu thành công, vui lòng đăng nhập lại")


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ApiResponse[UserDetail])
def create_user(body: UserCreate, db: AccountDbSession,
                actor: Annotated[User, Depends(require_admin_permission(c.USER_CREATE))]):
    return ok(user_service.create_user(db, actor, body), "Tạo tài khoản thành công")


@router.get("", response_model=ApiResponse[UserPage],
            dependencies=[Depends(require_admin_permission(c.USER_VIEW))])
def list_users(
    db: AccountDbSession,
    search: Annotated[str | None, Query(max_length=255)] = None,
    role_id: uuid.UUID | None = None,
    is_active: bool | None = None,
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    """Nhận bộ lọc tùy chọn và tham số phân trang để truy vấn danh sách tài khoản."""
    return ok(user_service.list_users(db, search, role_id, is_active, page, page_size))


@router.get("/{user_id}", response_model=ApiResponse[UserDetail],
            dependencies=[Depends(require_admin_permission(c.USER_VIEW))])
def user_detail(user_id: uuid.UUID, db: AccountDbSession):
    return ok(user_service.get_user(db, user_id))


@router.patch("/{user_id}", response_model=ApiResponse[UserDetail])
def update_user(user_id: uuid.UUID, body: UserUpdate, db: AccountDbSession,
                actor: Annotated[User, Depends(require_admin_permission(c.USER_UPDATE))]):
    return ok(user_service.update_user(db, actor, user_id, body), "Cập nhật tài khoản thành công")


@router.patch("/{user_id}/status", response_model=ApiResponse[None])
def update_status(user_id: uuid.UUID, body: UserStatusUpdate, db: AccountDbSession,
                  actor: Annotated[User, Depends(require_admin_permission(c.USER_STATUS_MANAGE))]):
    user_service.set_status(db, actor, user_id, body.is_active)
    return ok(message="Cập nhật trạng thái tài khoản thành công")
