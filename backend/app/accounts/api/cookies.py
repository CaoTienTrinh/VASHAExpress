from fastapi import Response

from app.core.config import get_settings
from app.accounts.constants import (ACCESS_COOKIE, ACCESS_TOKEN_TTL, REFRESH_COOKIE,
                                REFRESH_TOKEN_TTL)


def _options() -> dict:
    return {"httponly": True, "secure": get_settings().cookie_secure, "samesite": "lax", "path": "/"}


def set_access_cookie(response: Response, token: str) -> None:
    response.set_cookie(ACCESS_COOKIE, token, max_age=ACCESS_TOKEN_TTL, **_options())


def set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(REFRESH_COOKIE, token, max_age=REFRESH_TOKEN_TTL, **_options())


def clear_auth_cookies(response: Response) -> None:
    for name in (ACCESS_COOKIE, REFRESH_COOKIE):
        response.delete_cookie(name, **_options())
