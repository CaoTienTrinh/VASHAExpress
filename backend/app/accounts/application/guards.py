"""Quy tắc bảo vệ quyền quản trị dùng chung."""
from app.accounts.ports import AccountRepository

from app.accounts.constants import ROLE_ADMIN
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.accounts.models import User


def lock_admin_operation(repo: AccountRepository, actor: User, permission: str) -> None:
    """Khóa đến hết transaction rồi kiểm tra lại người thực hiện.

    Nhờ vậy hai Admin thao tác lên nhau cùng lúc không thể làm mất hết Admin.
    """
    repo.lock_admin(actor)
    if not actor.is_active:
        raise UnauthorizedError("Tài khoản đã bị vô hiệu hóa")
    if permission not in {p.code for p in actor.role.permissions}:
        raise ForbiddenError("Bạn không có quyền thực hiện thao tác này")


def require_admin_actor(actor: User) -> None:
    """Vai trò tự tạo dù có quyền cũng không được tác động lên Admin."""
    if actor.role.name != ROLE_ADMIN:
        raise ForbiddenError("Chỉ Admin được thực hiện thao tác trên tài khoản hoặc vai trò Admin")
