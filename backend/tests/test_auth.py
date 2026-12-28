"""Kiểm tra đăng nhập lần đầu, đổi mật khẩu và thời hạn của cookie xác thực."""
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie

import jwt
from fastapi import Response
from sqlalchemy import select

from app.api import cookies
from app.core.config import get_settings
from app.core.security import create_access_token
from app.models import RefreshToken, User


def test_first_login_and_password_change(client, sessions):
    """Kiểm tra quyền truy cập trước và sau khi đổi mật khẩu khởi tạo, cùng việc kết thúc phiên cũ."""
    old = get_settings().seed_admin_password
    # Dùng mốc cố định để kiểm tra updated_at thay đổi sau khi đăng nhập.
    initial = datetime(2020, 1, 1, tzinfo=timezone.utc)
    with sessions() as db:
        user = db.scalar(select(User))
        user.updated_at = initial
        db.commit()
    response = client.post("/api/v1/auth/login", json={"username": "admin", "password": old})
    assert response.status_code == 200
    assert response.json()["data"]["must_change_password"]
    assert "password_hash" not in response.text
    for name in ("access_token", "refresh_token"):
        assert name in client.cookies and name not in response.text
    with sessions() as db:
        saved = db.get(User, user.id)
        assert saved.updated_at.year > initial.year and saved.last_login_at
        assert saved.created_at == user.created_at
    assert client.get("/api/v1/users/me").status_code == 200
    assert client.get("/api/v1/users").status_code == 403
    path = "/api/v1/users/me/password"
    assert client.patch(path, json=dict(current_password=old, new_password=old)).status_code == 400
    assert client.patch(path, json=dict(current_password=old, new_password=old+"1")).status_code == 200
    assert not client.cookies
    with sessions() as db:
        assert db.scalar(select(RefreshToken)).revoked_at
        assert not db.get(User, user.id).must_change_password
    assert client.post("/api/v1/auth/login", json=dict(username="admin", password=old+"1")).status_code == 200
    assert client.get("/api/v1/users").status_code == 200


def test_cookie_uses_actual_expiry(monkeypatch, admin):
    token = create_access_token(admin.id)
    claims = jwt.decode(token.value, get_settings().jwt_secret, algorithms=["HS256"])
    assert claims["exp"] == token.expires_at.timestamp()
    assert claims["exp"] - claims["iat"] == 1800
    for seconds, expected in [(45.7, 45), (-2, 0)]:
        now = token.expires_at - timedelta(seconds=seconds)
        monkeypatch.setattr(cookies, "utcnow", lambda: now)
        response = Response()
        cookies.set_token_cookie(response, "access_token", token)
        cookie = SimpleCookie(response.headers["set-cookie"])["access_token"]
        assert int(cookie["max-age"]) == expected
        assert cookie["httponly"] and cookie["samesite"] == "lax"
