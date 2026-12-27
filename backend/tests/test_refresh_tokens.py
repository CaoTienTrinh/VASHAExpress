from datetime import timedelta

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_token, utcnow
from app.models import RefreshToken


def test_login_refresh_logout(client, sessions):
    credentials = dict(username="admin", password=get_settings().seed_admin_password)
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
