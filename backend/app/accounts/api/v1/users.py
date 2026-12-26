import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.accounts.api.cookies import clear_auth_cookies
from app.accounts.api.deps import CurrentUser, Accounts, require_permission
from app.accounts import constants as c
from app.core.responses import ApiResponse, ok
from app.accounts.models import User
from app.accounts.schemas.auth import ChangePasswordRequest
from app.accounts.schemas.user import (ProfileOut, UserCreate, UserDetail, UserPage,
                              UserStatusUpdate, UserUpdate)
from app.accounts.application import auth_service, user_service

router = APIRouter(prefix="/users", tags=["Tài khoản"])


# /me phải khai báo trước /{user_id}
@router.get("/me", response_model=ApiResponse[ProfileOut])
def my_profile(user: CurrentUser):
    return ok(user)


@router.patch("/me/password", response_model=ApiResponse[None])
def change_password(body: ChangePasswordRequest, response: Response, repo: Accounts, user: CurrentUser):
    auth_service.change_password(repo, user.id, body.current_password, body.new_password)
    clear_auth_cookies(response)
    return ok(message="Đổi mật khẩu thành công, vui lòng đăng nhập lại")


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ApiResponse[UserDetail])
def create_user(body: UserCreate, repo: Accounts,
                actor: Annotated[User, Depends(require_permission(c.USER_CREATE))]):
    return ok(user_service.create_user(repo, actor, body), "Tạo tài khoản thành công")


@router.get("", response_model=ApiResponse[UserPage],
            dependencies=[Depends(require_permission(c.USER_VIEW))])
def list_users(
    repo: Accounts,
    search: Annotated[str | None, Query(max_length=255)] = None,
    role_id: uuid.UUID | None = None,
    is_active: bool | None = None,
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return ok(user_service.list_users(repo, search, role_id, is_active, page, page_size))


@router.get("/{user_id}", response_model=ApiResponse[UserDetail],
            dependencies=[Depends(require_permission(c.USER_VIEW))])
def user_detail(user_id: uuid.UUID, repo: Accounts):
    return ok(user_service.get_user(repo, user_id))


@router.patch("/{user_id}", response_model=ApiResponse[UserDetail])
def update_user(user_id: uuid.UUID, body: UserUpdate, repo: Accounts,
                actor: Annotated[User, Depends(require_permission(c.USER_UPDATE))]):
    return ok(user_service.update_user(repo, actor, user_id, body), "Cập nhật tài khoản thành công")


@router.patch("/{user_id}/status", response_model=ApiResponse[None])
def update_status(user_id: uuid.UUID, body: UserStatusUpdate, repo: Accounts,
                  actor: Annotated[User, Depends(require_permission(c.USER_STATUS_MANAGE))]):
    user_service.set_status(repo, actor, user_id, body.is_active)
    return ok(message="Cập nhật trạng thái tài khoản thành công")
