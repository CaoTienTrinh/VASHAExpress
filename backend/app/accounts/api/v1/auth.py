from fastapi import APIRouter, Response

from app.accounts.api.cookies import clear_auth_cookies, set_access_cookie, set_refresh_cookie
from app.accounts.api.deps import Accounts, RefreshCookie
from app.core.responses import ApiResponse, ok
from app.accounts.schemas.auth import LoginRequest
from app.accounts.schemas.user import ProfileOut
from app.accounts.application import auth_service

router = APIRouter(prefix="/auth", tags=["Xác thực"])


@router.post("/login", response_model=ApiResponse[ProfileOut])
def login(body: LoginRequest, response: Response, repo: Accounts):
    user, access, refresh = auth_service.login(repo, body.username, body.password)
    set_access_cookie(response, access)
    set_refresh_cookie(response, refresh)
    return ok(user, "Đăng nhập thành công")


@router.post("/logout", response_model=ApiResponse[None])
def logout(response: Response, repo: Accounts, token: RefreshCookie):
    auth_service.logout(repo, token)
    clear_auth_cookies(response)
    return ok(message="Đăng xuất thành công")


@router.post("/refresh", response_model=ApiResponse[None])
def refresh(response: Response, repo: Accounts, token: RefreshCookie):
    set_access_cookie(response, auth_service.refresh(repo, token))
    return ok(message="Làm mới Access Token thành công")
