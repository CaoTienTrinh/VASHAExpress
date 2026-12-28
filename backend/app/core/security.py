"""Băm và kiểm tra mật khẩu, phát hành access token và xử lý giá trị refresh token."""
import hashlib
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings
from app.core.constants import ACCESS_TOKEN_TTL, JWT_ALGORITHM
from app.core.exceptions import UnauthorizedError

_hasher = PasswordHasher()
# Dùng khi username không tồn tại để thời gian phản hồi tương đương
DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Trả về False khi sai mật khẩu hoặc chuỗi băm lưu trữ không hợp lệ."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


@dataclass(frozen=True)
class IssuedToken:
    """Mang giá trị token và hạn dùng, ẩn giá trị token khỏi repr."""
    value: str = field(repr=False)
    expires_at: datetime


def create_access_token(user_id: uuid.UUID) -> IssuedToken:
    """Ký JWT chứa ID tài khoản, thời điểm phát hành và thời điểm hết hạn."""
    # JWT lưu exp với độ chính xác đến giây.
    now = utcnow().replace(microsecond=0)
    expires_at = now + timedelta(seconds=ACCESS_TOKEN_TTL)
    payload = {"sub": str(user_id), "iat": now, "exp": expires_at}
    value = jwt.encode(payload, get_settings().jwt_secret, algorithm=JWT_ALGORITHM)
    return IssuedToken(value, expires_at)


def decode_access_token(token: str) -> uuid.UUID:
    """Xác minh JWT và lấy ID tài khoản, trả lỗi xác thực khi token không hợp lệ."""
    try:
        payload = jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "iat", "exp"]},
        )
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise UnauthorizedError("Access Token không hợp lệ hoặc đã hết hạn") from exc


def generate_refresh_token() -> str:
    """Sinh giá trị ngẫu nhiên dùng làm refresh token."""
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    """Tạo giá trị băm để lưu và tra cứu refresh token trong database."""
    return hashlib.sha256(token.encode()).hexdigest()
