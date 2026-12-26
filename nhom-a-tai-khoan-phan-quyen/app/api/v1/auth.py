from fastapi import APIRouter, Response

from app.api.cookies import clear_auth_cookies, set_access_cookie, set_refresh_cookie
from app.api.deps import DbSession, RefreshCookie
from app.core.responses import ApiResponse, ok
from app.schemas.auth import LoginRequest
from app.schemas.user import ProfileOut
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Xác thực"])


@router.post("/login", response_model=ApiResponse[ProfileOut])
def login(body: LoginRequest, response: Response, db: DbSession):
    user, access, refresh = auth_service.login(db, body.username, body.password)
    set_access_cookie(response, access)
    set_refresh_cookie(response, refresh)
    return ok(user, "Đăng nhập thành công")


@router.post("/logout", response_model=ApiResponse[None])
def logout(response: Response, db: DbSession, token: RefreshCookie):
    auth_service.logout(db, token)
    clear_auth_cookies(response)
    return ok(message="Đăng xuất thành công")


@router.post("/refresh", response_model=ApiResponse[None])
def refresh(response: Response, db: DbSession, token: RefreshCookie):
    set_access_cookie(response, auth_service.refresh(db, token))
    return ok(message="Làm mới Access Token thành công")
