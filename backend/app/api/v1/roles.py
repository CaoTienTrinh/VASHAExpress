"""Cung cấp API quản lý vai trò và danh sách quyền của từng vai trò."""
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps import AccountDbSession, require_admin_permission
from app.core import constants as c
from app.core.responses import ApiResponse, ok
from app.models import User
from app.schemas.role import (PermissionOut, RoleCreate, RoleOut,
                              RolePermissionsUpdate, RoleUpdate)
from app.services import role_service

router = APIRouter(tags=["Vai trò và phân quyền"])

# Cả hai dependency đều yêu cầu vai trò Admin, với mã quyền riêng cho từng nhóm API.
RoleManager = Annotated[User, Depends(require_admin_permission(c.ROLE_MANAGE))]
PermissionManager = Annotated[User, Depends(require_admin_permission(c.PERMISSION_MANAGE))]


@router.get("/roles", response_model=ApiResponse[list[RoleOut]])
def list_roles(db: AccountDbSession, _: RoleManager):
    return ok(role_service.list_roles(db))


@router.get("/roles/{role_id}", response_model=ApiResponse[RoleOut])
def role_detail(role_id: uuid.UUID, db: AccountDbSession, _: RoleManager):
    return ok(role_service.get_role(db, role_id))


@router.post("/roles", status_code=status.HTTP_201_CREATED, response_model=ApiResponse[RoleOut])
def create_role(body: RoleCreate, db: AccountDbSession, actor: RoleManager):
    return ok(role_service.create_role(db, actor, body), "Tạo vai trò thành công")


@router.patch("/roles/{role_id}", response_model=ApiResponse[RoleOut])
def update_role(role_id: uuid.UUID, body: RoleUpdate, db: AccountDbSession, actor: RoleManager):
    return ok(role_service.update_role(db, actor, role_id, body), "Cập nhật vai trò thành công")


@router.delete("/roles/{role_id}", response_model=ApiResponse[None])
def delete_role(role_id: uuid.UUID, db: AccountDbSession, actor: RoleManager):
    role_service.delete_role(db, actor, role_id)
    return ok(message="Xóa vai trò thành công")


@router.get("/permissions", response_model=ApiResponse[list[PermissionOut]])
def list_permissions(db: AccountDbSession, _: PermissionManager):
    return ok(role_service.list_permissions(db))


@router.get("/roles/{role_id}/permissions", response_model=ApiResponse[list[PermissionOut]])
def role_permissions(role_id: uuid.UUID, db: AccountDbSession, _: PermissionManager):
    return ok(role_service.get_role(db, role_id).permissions)


@router.put("/roles/{role_id}/permissions", response_model=ApiResponse[list[PermissionOut]])
def set_permissions(role_id: uuid.UUID, body: RolePermissionsUpdate, db: AccountDbSession, actor: PermissionManager):
    """Thay toàn bộ quyền của vai trò bằng danh sách gửi trong request."""
    permissions = role_service.set_role_permissions(db, actor, role_id, body.permission_ids)
    return ok(permissions, "Cập nhật quyền thành công")
