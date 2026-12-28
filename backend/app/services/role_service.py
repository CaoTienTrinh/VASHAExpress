"""Quản lý vai trò (BE-10) và phân quyền (BE-11).

Trong các thao tác ghi, actor là tài khoản thực hiện yêu cầu.
"""
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import constants as c
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.logging import logger
from app.models import Permission, Role, User
from app.schemas.role import RoleCreate, RoleUpdate
from app.services import guards


def list_roles(db: Session) -> list[Role]:
    return list(db.scalars(select(Role).order_by(Role.name)))


def list_permissions(db: Session) -> list[Permission]:
    return list(db.scalars(select(Permission).order_by(Permission.code)))


def get_role(db: Session, role_id: uuid.UUID) -> Role:
    role = db.get(Role, role_id)
    if role is None:
        raise NotFoundError("Không tìm thấy vai trò")
    return role


def _ensure_name_free(db: Session, name: str, exclude_id: uuid.UUID | None = None) -> None:
    """Kiểm tra trùng tên không phân biệt hoa thường, bỏ qua vai trò đang sửa nếu có exclude_id."""
    stmt = select(Role.id).where(func.lower(Role.name) == name.lower())
    if exclude_id:
        stmt = stmt.where(Role.id != exclude_id)
    if db.scalar(stmt):
        raise ConflictError("Tên vai trò đã tồn tại")


def create_role(db: Session, actor: User, body: RoleCreate) -> Role:
    """Kiểm tra quyền quản trị và tạo vai trò với tên chưa được sử dụng."""
    guards.lock_admin_operation(db, actor, c.ROLE_MANAGE)
    _ensure_name_free(db, body.name)
    role = Role(name=body.name, description=body.description)
    db.add(role)
    db.commit()
    db.refresh(role)
    logger.info("role_created actor=%s role_id=%s", actor.id, role.id)
    return role


def update_role(db: Session, actor: User, role_id: uuid.UUID, body: RoleUpdate) -> Role:
    """Cập nhật các trường được gửi, giữ tên của vai trò mặc định."""
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise BadRequestError("Không có dữ liệu cần cập nhật")
    guards.lock_admin_operation(db, actor, c.ROLE_MANAGE)
    role = get_role(db, role_id)
    db.refresh(role)
    name = changes.get("name")
    if name is not None and name != role.name:
        if role.name in c.DEFAULT_ROLES:
            raise ConflictError("Không được đổi tên vai trò mặc định")
        _ensure_name_free(db, name, exclude_id=role.id)
    for field, value in changes.items():
        setattr(role, field, value)
    db.commit()
    logger.info("role_updated actor=%s role_id=%s", actor.id, role.id)
    return role


def delete_role(db: Session, actor: User, role_id: uuid.UUID) -> None:
    """Xóa vai trò tùy chỉnh khi vai trò đó không được gán cho tài khoản nào."""
    guards.lock_admin_operation(db, actor, c.ROLE_MANAGE)
    role = get_role(db, role_id)
    if role.name in c.DEFAULT_ROLES:
        raise ConflictError("Không được xóa vai trò mặc định")
    if db.scalar(select(func.count(User.id)).where(User.role_id == role.id)):
        raise ConflictError("Vai trò đang được gán cho tài khoản")
    role.permissions.clear()  # xóa liên kết trong role_permissions trước
    db.flush()
    db.delete(role)
    db.commit()
    logger.info("role_deleted actor=%s role_id=%s", actor.id, role_id)


def set_role_permissions(db: Session, actor: User, role_id: uuid.UUID,
                         permission_ids: list[uuid.UUID]) -> list[Permission]:
    """Thay toàn bộ quyền của vai trò bằng các ID được gửi và bảo vệ quyền thiết yếu của Admin."""
    guards.lock_admin_operation(db, actor, c.PERMISSION_MANAGE)
    role = get_role(db, role_id)
    db.refresh(role, ["permissions"])

    # Gộp ID trùng để so sánh số quyền yêu cầu với số quyền tìm được.
    wanted = set(permission_ids)
    permissions = list(db.scalars(
        select(Permission).where(Permission.id.in_(wanted)).order_by(Permission.code)
    ))
    if len(permissions) != len(wanted):
        missing = wanted - {p.id for p in permissions}
        raise NotFoundError("Có quyền không tồn tại", {"permission_ids": [str(i) for i in missing]})

    if role.name == c.ROLE_ADMIN:
        lost = c.ESSENTIAL_ADMIN_PERMISSIONS - {p.code for p in permissions}
        if lost:
            raise ConflictError("Không được loại bỏ quyền quản trị thiết yếu của Admin",
                                {"missing_permissions": sorted(lost)})

    role.permissions = permissions
    db.commit()
    logger.info("role_permissions_updated actor=%s role_id=%s", actor.id, role.id)
    return permissions
