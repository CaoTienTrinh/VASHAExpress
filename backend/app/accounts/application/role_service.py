"""Quản lý vai trò (BE-10) và phân quyền (BE-11)."""
import uuid

from app.accounts.ports import AccountRepository

from app.accounts import constants as c
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.logging import logger
from app.accounts.models import Permission, Role, User
from app.accounts.schemas.role import RoleCreate, RoleUpdate
from app.accounts.application import guards


def list_roles(repo: AccountRepository) -> list[Role]:
    return repo.roles()


def list_permissions(repo: AccountRepository) -> list[Permission]:
    return repo.permissions()


def get_role(repo: AccountRepository, role_id: uuid.UUID) -> Role:
    role = repo.role(role_id)
    if role is None:
        raise NotFoundError("Không tìm thấy vai trò")
    return role


def _ensure_name_free(repo: AccountRepository, name: str, exclude_id: uuid.UUID | None = None) -> None:
    if repo.role_name_exists(name, exclude_id):
        raise ConflictError("Tên vai trò đã tồn tại")


def create_role(repo: AccountRepository, actor: User, body: RoleCreate) -> Role:
    guards.lock_admin_operation(repo, actor, c.ROLE_MANAGE)
    _ensure_name_free(repo, body.name)
    role = Role(name=body.name, description=body.description)
    repo.add(role)
    repo.commit()
    repo.refresh(role)
    logger.info("role_created actor=%s role_id=%s", actor.id, role.id)
    return role


def update_role(repo: AccountRepository, actor: User, role_id: uuid.UUID, body: RoleUpdate) -> Role:
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise BadRequestError("Không có dữ liệu cần cập nhật")
    guards.lock_admin_operation(repo, actor, c.ROLE_MANAGE)
    role = get_role(repo, role_id)
    repo.refresh(role)
    if role.name == c.ROLE_ADMIN:
        guards.require_admin_actor(actor)
    name = changes.get("name")
    if name is not None and name != role.name:
        if role.name in c.DEFAULT_ROLES:
            raise ConflictError("Không được đổi tên vai trò mặc định")
        _ensure_name_free(repo, name, exclude_id=role.id)
    for field, value in changes.items():
        setattr(role, field, value)
    repo.commit()
    logger.info("role_updated actor=%s role_id=%s", actor.id, role.id)
    return role


def delete_role(repo: AccountRepository, actor: User, role_id: uuid.UUID) -> None:
    guards.lock_admin_operation(repo, actor, c.ROLE_MANAGE)
    role = get_role(repo, role_id)
    if role.name in c.DEFAULT_ROLES:
        raise ConflictError("Không được xóa vai trò mặc định")
    if repo.role_in_use(role.id):
        raise ConflictError("Vai trò đang được gán cho tài khoản")
    repo.delete_role(role)
    repo.commit()
    logger.info("role_deleted actor=%s role_id=%s", actor.id, role_id)


def set_role_permissions(repo: AccountRepository, actor: User, role_id: uuid.UUID,
                         permission_ids: list[uuid.UUID]) -> list[Permission]:
    guards.lock_admin_operation(repo, actor, c.PERMISSION_MANAGE)
    role = get_role(repo, role_id)
    repo.refresh(role, ["permissions"])
    if role.name == c.ROLE_ADMIN:
        guards.require_admin_actor(actor)

    wanted = set(permission_ids)
    permissions = repo.permissions(wanted)
    if len(permissions) != len(wanted):
        missing = wanted - {p.id for p in permissions}
        raise NotFoundError("Có quyền không tồn tại", {"permission_ids": [str(i) for i in missing]})

    if role.name == c.ROLE_ADMIN:
        lost = c.ESSENTIAL_ADMIN_PERMISSIONS - {p.code for p in permissions}
        if lost:
            raise ConflictError("Không được loại bỏ quyền quản trị thiết yếu của Admin",
                                {"missing_permissions": sorted(lost)})

    role.permissions = permissions
    repo.commit()
    logger.info("role_permissions_updated actor=%s role_id=%s", actor.id, role.id)
    return permissions
