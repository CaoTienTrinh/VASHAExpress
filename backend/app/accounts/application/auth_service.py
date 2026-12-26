from datetime import timedelta

from app.accounts.ports import AccountRepository

from app.accounts import security
from app.accounts.constants import REFRESH_TOKEN_TTL
from app.core.exceptions import BadRequestError, UnauthorizedError
from app.core.logging import logger
from app.accounts.models import RefreshToken, User


def revoke_refresh_tokens(repo: AccountRepository, user_id) -> None:
    repo.revoke_user_tokens(user_id, security.utcnow())


def login(repo: AccountRepository, username: str, password: str) -> tuple[User, str, str]:
    user = repo.lock_login(username)
    password_ok = security.verify_password(password, user.password_hash if user else security.DUMMY_HASH)
    if user is None or not password_ok or not user.is_active:
        logger.warning("login_failed user_id=%s", user.id if user else None)
        raise UnauthorizedError("Tên đăng nhập hoặc mật khẩu không đúng")

    revoke_refresh_tokens(repo, user.id)
    now = security.utcnow()
    refresh_token = security.generate_refresh_token()
    repo.add(RefreshToken(
        user_id=user.id,
        token_hash=security.hash_token(refresh_token),
        created_at=now,
        expires_at=now + timedelta(seconds=REFRESH_TOKEN_TTL),
    ))
    user.last_login_at = now
    repo.commit()
    logger.info("login_success user_id=%s", user.id)
    return user, security.create_access_token(user.id), refresh_token


def logout(repo: AccountRepository, refresh_token: str | None) -> None:
    if not refresh_token:
        return
    repo.revoke_token(security.hash_token(refresh_token), security.utcnow())
    repo.commit()


def refresh(repo: AccountRepository, refresh_token: str | None) -> str:
    error = UnauthorizedError("Refresh Token không hợp lệ, vui lòng đăng nhập lại")
    if not refresh_token:
        raise error
    record = repo.refresh_token(security.hash_token(refresh_token))
    now = security.utcnow()
    if record is None or record.revoked_at is not None or record.expires_at <= now:
        raise error
    user = repo.user(record.user_id)
    if user is None or not user.is_active:
        raise error
    record.last_used_at = now
    repo.commit()
    return security.create_access_token(user.id)


def change_password(repo: AccountRepository, user_id, current_password: str, new_password: str) -> None:
    user = repo.lock_user(user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("Tài khoản không còn hiệu lực")
    if not security.verify_password(current_password, user.password_hash):
        raise BadRequestError("Mật khẩu hiện tại không đúng")
    if new_password == current_password:
        raise BadRequestError("Mật khẩu mới phải khác mật khẩu hiện tại")
    user.password_hash = security.hash_password(new_password)
    user.must_change_password = False
    user.updated_at = security.utcnow()
    revoke_refresh_tokens(repo, user.id)
    repo.commit()
    logger.info("password_changed user_id=%s", user.id)
