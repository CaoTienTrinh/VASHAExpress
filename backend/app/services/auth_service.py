"""Quản lý đăng nhập, vòng đời refresh token và đổi mật khẩu."""
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import security
from app.core.constants import REFRESH_TOKEN_TTL
from app.core.exceptions import BadRequestError, UnauthorizedError
from app.core.logging import logger
from app.models import RefreshToken, User


def _lock_user(db: Session, *condition) -> User | None:
    """Khóa dòng tài khoản đến hết transaction và nạp lại dữ liệu đã có trong session."""
    stmt = (
        select(User)
        .where(*condition)
        .with_for_update(key_share=True)  # FOR NO KEY UPDATE
        .execution_options(populate_existing=True)
    )
    return db.scalar(stmt)


def revoke_refresh_tokens(db: Session, user_id) -> None:
    """Đánh dấu thu hồi mọi refresh token chưa bị thu hồi. Hàm gọi chịu trách nhiệm commit."""
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=security.utcnow())
    )


def login(db: Session, username: str, password: str) -> tuple[User, security.IssuedToken, security.IssuedToken]:
    """Xác thực tài khoản, thu hồi refresh token cũ và tạo phiên đăng nhập mới."""
    user = _lock_user(db, User.username == username)
    password_ok = security.verify_password(password, user.password_hash if user else security.DUMMY_HASH)
    if user is None or not password_ok or not user.is_active:
        logger.warning("login_failed user_id=%s", user.id if user else None)
        raise UnauthorizedError("Tên đăng nhập hoặc mật khẩu không đúng")

    revoke_refresh_tokens(db, user.id)
    now = security.utcnow()
    refresh_token = security.IssuedToken(
        security.generate_refresh_token(), now + timedelta(seconds=REFRESH_TOKEN_TTL)
    )
    db.add(RefreshToken(
        user_id=user.id,
        token_hash=security.hash_token(refresh_token.value),
        created_at=now,
        expires_at=refresh_token.expires_at,
    ))
    user.last_login_at = now
    db.commit()
    logger.info("login_success user_id=%s", user.id)
    return user, security.create_access_token(user.id), refresh_token


def logout(db: Session, refresh_token: str | None) -> None:
    """Thu hồi refresh token nhận từ cookie nếu token đó chưa bị thu hồi."""
    if not refresh_token:
        return
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == security.hash_token(refresh_token), RefreshToken.revoked_at.is_(None))
        .values(revoked_at=security.utcnow())
    )
    db.commit()


def refresh(db: Session, refresh_token: str | None) -> security.IssuedToken:
    """Cấp access token mới và ghi nhận lần dùng refresh token, giữ nguyên hạn của refresh token."""
    error = UnauthorizedError("Refresh Token không hợp lệ, vui lòng đăng nhập lại")
    if not refresh_token:
        raise error
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == security.hash_token(refresh_token)))
    now = security.utcnow()
    if record is None or record.revoked_at is not None or record.expires_at <= now:
        raise error
    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise error
    record.last_used_at = now
    db.commit()
    return security.create_access_token(user.id)


def change_password(db: Session, user_id, current_password: str, new_password: str) -> None:
    """Đổi mật khẩu, bỏ yêu cầu đổi mật khẩu khởi tạo và thu hồi refresh token trong cùng transaction."""
    user = _lock_user(db, User.id == user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("Tài khoản không còn hiệu lực")
    if not security.verify_password(current_password, user.password_hash):
        raise BadRequestError("Mật khẩu hiện tại không đúng")
    if new_password == current_password:
        raise BadRequestError("Mật khẩu mới phải khác mật khẩu hiện tại")
    user.password_hash = security.hash_password(new_password)
    user.must_change_password = False
    revoke_refresh_tokens(db, user.id)
    db.commit()
    logger.info("password_changed user_id=%s", user.id)
