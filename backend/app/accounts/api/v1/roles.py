import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.accounts.api.deps import Accounts, require_permission
from app.accounts import constants as c
from app.core.responses import ApiResponse, ok
from app.accounts.models import User
from app.accounts.schemas.role import (PermissionOut, RoleCreate, RoleOut,
                              RolePermissionsUpdate, RoleUpdate)
from app.accounts.application import role_service

router = APIRouter(tags=["Vai trò và phân quyền"])

RoleManager = Annotated[User, Depends(require_permission(c.ROLE_MANAGE))]
PermissionManager = Annotated[User, Depends(require_permission(c.PERMISSION_MANAGE))]


@router.get("/roles", response_model=ApiResponse[list[RoleOut]])
def list_roles(repo: Accounts, _: RoleManager):
    return ok(role_service.list_roles(repo))


@router.get("/roles/{role_id}", response_model=ApiResponse[RoleOut])
def role_detail(role_id: uuid.UUID, repo: Accounts, _: RoleManager):
    return ok(role_service.get_role(repo, role_id))


@router.post("/roles", status_code=status.HTTP_201_CREATED, response_model=ApiResponse[RoleOut])
def create_role(body: RoleCreate, repo: Accounts, actor: RoleManager):
    return ok(role_service.create_role(repo, actor, body), "Tạo vai trò thành công")


@router.patch("/roles/{role_id}", response_model=ApiResponse[RoleOut])
def update_role(role_id: uuid.UUID, body: RoleUpdate, repo: Accounts, actor: RoleManager):
    return ok(role_service.update_role(repo, actor, role_id, body), "Cập nhật vai trò thành công")


@router.delete("/roles/{role_id}", response_model=ApiResponse[None])
def delete_role(role_id: uuid.UUID, repo: Accounts, actor: RoleManager):
    role_service.delete_role(repo, actor, role_id)
    return ok(message="Xóa vai trò thành công")


@router.get("/permissions", response_model=ApiResponse[list[PermissionOut]])
def list_permissions(repo: Accounts, _: PermissionManager):
    return ok(role_service.list_permissions(repo))


@router.get("/roles/{role_id}/permissions", response_model=ApiResponse[list[PermissionOut]])
def role_permissions(role_id: uuid.UUID, repo: Accounts, _: PermissionManager):
    return ok(role_service.get_role(repo, role_id).permissions)


@router.put("/roles/{role_id}/permissions", response_model=ApiResponse[list[PermissionOut]])
def set_permissions(role_id: uuid.UUID, body: RolePermissionsUpdate, repo: Accounts, actor: PermissionManager):
    permissions = role_service.set_role_permissions(repo, actor, role_id, body.permission_ids)
    return ok(permissions, "Cập nhật quyền thành công")
