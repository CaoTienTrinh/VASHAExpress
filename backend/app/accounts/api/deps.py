from typing import Annotated

from fastapi import Depends, Security
from fastapi.security import APIKeyCookie
from sqlalchemy.orm import Session

from app.accounts.constants import ACCESS_COOKIE, REFRESH_COOKIE
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.accounts.security import decode_access_token
from app.persistence.session import get_db
from app.accounts.ports import AccountRepository
from app.accounts.repository import SqlAccountRepository
from app.accounts.models import User

access_cookie = APIKeyCookie(name=ACCESS_COOKIE, auto_error=False)
refresh_cookie = APIKeyCookie(name=REFRESH_COOKIE, auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]
RefreshCookie = Annotated[str | None, Security(refresh_cookie)]


def get_repository(db: DbSession) -> AccountRepository:
    return SqlAccountRepository(db)


Accounts = Annotated[AccountRepository, Depends(get_repository)]


def get_current_user(repo: Accounts, token: Annotated[str | None, Security(access_cookie)]) -> User:
    """Chỉ xác thực, dùng cho API được gọi khi chưa đổi mật khẩu."""
    if not token:
        raise UnauthorizedError("Chưa đăng nhập")
    user = repo.user(decode_access_token(token))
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
