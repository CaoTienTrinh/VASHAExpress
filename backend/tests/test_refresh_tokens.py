"""Kiểm tra vòng đời refresh token và các chỉ mục bảo vệ phiên đăng nhập."""
from datetime import timedelta

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.security import hash_token, utcnow
from app.models import RefreshToken, User


def test_login_refresh_logout(client, sessions):
    """Kiểm tra phiên cũ bị thu hồi, làm mới access token và từ chối refresh token sau logout."""
    credentials = dict(username="admin", password=get_settings().seed_admin_password)
    # Lần đăng nhập thứ hai tạo token mới để kiểm tra token cũ đã bị thu hồi.
    for _ in range(2):
        assert client.post("/api/v1/auth/login", json=credentials).status_code == 200
    token = client.cookies["refresh_token"]
    with sessions() as db:
        records = list(db.scalars(select(RefreshToken)))
        assert len(records) == 2
        active, = [r for r in records if not r.revoked_at]
        assert active.token_hash == hash_token(token)
        assert active.expires_at - active.created_at == timedelta(days=7)
    client.cookies.delete("access_token")
    response = client.post("/api/v1/auth/refresh")
    assert response.status_code == 200 and response.json()["data"] is None
    assert "refresh_token" not in response.headers["set-cookie"]
    assert client.get("/api/v1/users").status_code == 403
    with sessions() as db:
        saved = db.get(RefreshToken, active.id)
        assert saved.last_used_at and saved.expires_at == active.expires_at
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert not client.cookies
    client.cookies.set("refresh_token", token)
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_expired_refresh(client, sessions):
    credentials = dict(username="admin", password=get_settings().seed_admin_password)
    client.post("/api/v1/auth/login", json=credentials)
    with sessions() as db:
        db.scalar(select(RefreshToken)).expires_at = utcnow() - timedelta(seconds=5)
        db.commit()
    assert client.post("/api/v1/auth/refresh").status_code == 401
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert not client.cookies


def test_refresh_token_indexes(sessions):
    with sessions() as db:
        indexes = {i["name"]: i for i in inspect(db.get_bind()).get_indexes("refresh_tokens")}
        assert indexes["idx_refresh_tokens_user_id"]["column_names"] == ["user_id"]
        assert not indexes["idx_refresh_tokens_user_id"]["unique"]
        assert indexes["uq_refresh_tokens_active_user"]["unique"]

        user_id = db.scalar(select(User.id))
        now = utcnow()
        # Có thể giữ nhiều token đã thu hồi. Token hết hạn vẫn cần được thu hồi.
        for i in range(3):
            db.add(RefreshToken(
                user_id=user_id, token_hash=hash_token(str(i)),
                expires_at=now - timedelta(days=1), revoked_at=now if i < 2 else None,
            ))
        db.flush()
        db.add(RefreshToken(
            user_id=user_id, token_hash=hash_token("new"), expires_at=now + timedelta(days=1),
        ))
        with pytest.raises(IntegrityError):
            db.flush()
