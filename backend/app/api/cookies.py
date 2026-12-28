"""Dùng chung cấu hình khi đặt và xóa cookie xác thực."""
from fastapi import Response

from app.core.config import get_settings
from app.core.constants import ACCESS_COOKIE, REFRESH_COOKIE
from app.core.security import IssuedToken, utcnow


def _options() -> dict:
    return {"httponly": True, "secure": get_settings().cookie_secure, "samesite": "lax", "path": "/"}


def set_token_cookie(response: Response, name: str, token: IssuedToken) -> None:
    """Tính thời gian sống của cookie theo số giây còn lại của token."""
    remaining = max(0, int((token.expires_at - utcnow()).total_seconds()))
    response.set_cookie(name, token.value, max_age=remaining, **_options())


def clear_auth_cookies(response: Response) -> None:
    for name in (ACCESS_COOKIE, REFRESH_COOKIE):
        response.delete_cookie(name, **_options())
