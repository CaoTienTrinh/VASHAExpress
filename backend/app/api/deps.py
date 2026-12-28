"""Khai báo dependency FastAPI để lấy session, đọc cookie và kiểm tra quyền truy cập."""
from typing import Annotated

from fastapi import Depends, Security
from fastapi.security import APIKeyCookie
from sqlalchemy.orm import Session

from app.core.constants import ACCESS_COOKIE, REFRESH_COOKIE
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.db.session import get_account_db, get_operational_db
from app.models import User
from app.services.guards import require_admin_actor

access_cookie = APIKeyCookie(name=ACCESS_COOKIE, auto_error=False)
refresh_cookie = APIKeyCookie(name=REFRESH_COOKIE, auto_error=False)

# FastAPI mở session tương ứng khi endpoint khai báo một trong hai kiểu này.
AccountDbSession = Annotated[Session, Depends(get_account_db)]
OperationalDbSession = Annotated[Session, Depends(get_operational_db)]
# Cookie có thể vắng mặt, service quyết định cách xử lý theo từng thao tác.
RefreshCookie = Annotated[str | None, Security(refresh_cookie)]


def get_current_user(db: AccountDbSession, token: Annotated[str | None, Security(access_cookie)]) -> User:
    """Chỉ xác thực, dùng cho API được gọi khi chưa đổi mật khẩu."""
    if not token:
        raise UnauthorizedError("Chưa đăng nhập")
    user = db.get(User, decode_access_token(token))
    if user is None or not user.is_active:
        raise UnauthorizedError("Tài khoản không còn hiệu lực")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_permission(code: str):
    """Dùng cho mọi API nghiệp vụ: đã đổi mật khẩu và có quyền (đọc từ DB)."""
    def checker(user: CurrentUser) -> User:
        if user.must_change_password:
            raise ForbiddenError("Bạn phải đổi mật khẩu khởi tạo trước")
        if code not in {p.code for p in user.role.permissions}:
            raise ForbiddenError("Bạn không có quyền thực hiện thao tác này")
        return user

    return checker


def require_admin_permission(code: str):
    """BE-05 đến BE-11 yêu cầu cả vai trò ADMIN và quyền tương ứng."""
    def checker(user: Annotated[User, Depends(require_permission(code))]) -> User:
        require_admin_actor(user)
        return user

    return checker
