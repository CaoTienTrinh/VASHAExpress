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
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


@dataclass(frozen=True)
class IssuedToken:
    value: str = field(repr=False)
    expires_at: datetime


def create_access_token(user_id: uuid.UUID) -> IssuedToken:
    # JWT lưu exp với độ chính xác đến giây.
    now = utcnow().replace(microsecond=0)
    expires_at = now + timedelta(seconds=ACCESS_TOKEN_TTL)
    payload = {"sub": str(user_id), "iat": now, "exp": expires_at}
    value = jwt.encode(payload, get_settings().jwt_secret, algorithm=JWT_ALGORITHM)
    return IssuedToken(value, expires_at)


def decode_access_token(token: str) -> uuid.UUID:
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
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
