"""Quy tắc bảo vệ quyền quản trị dùng chung."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.constants import ADMIN_LOCK_KEY, ROLE_ADMIN
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.models import Role, User


def lock_admin_operation(db: Session, actor: User, permission: str) -> None:
    """Khóa đến hết transaction rồi kiểm tra lại người thực hiện.

    Nhờ vậy hai Admin thao tác lên nhau cùng lúc không thể làm mất hết Admin.
    """
    db.execute(select(func.pg_advisory_xact_lock(ADMIN_LOCK_KEY)))
    # Trong lúc chờ khóa, thao tác khác có thể đã đổi trạng thái hoặc quyền của actor.
    db.refresh(actor)
    if not actor.is_active:
        raise UnauthorizedError("Tài khoản đã bị vô hiệu hóa")
    if actor.must_change_password:
        raise ForbiddenError("Bạn phải đổi mật khẩu khởi tạo trước")
    db.refresh(actor.role)
    require_admin_actor(actor)
    db.refresh(actor.role, ["permissions"])
    if permission not in {p.code for p in actor.role.permissions}:
        raise ForbiddenError("Bạn không có quyền thực hiện thao tác này")


def require_admin_actor(actor: User) -> None:
    """Chỉ tài khoản ADMIN được thực hiện thao tác quản trị."""
    if actor.role.name != ROLE_ADMIN:
        raise ForbiddenError("Chỉ Admin được thực hiện thao tác quản trị")


def count_other_active_admins(db: Session, user: User) -> int:
    """Đếm Admin đang hoạt động ngoài tài khoản là đối tượng của thao tác."""
    stmt = (
        select(func.count(User.id))
        .join(Role, User.role_id == Role.id)
        .where(Role.name == ROLE_ADMIN, User.is_active.is_(True), User.id != user.id)
    )
    return db.scalar(stmt) or 0
