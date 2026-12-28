"""Kiểm tra vòng đời tài khoản qua API quản trị."""
from app.core.security import hash_token
from app.models import RefreshToken, User
from sqlalchemy import select


def test_account_lifecycle(client, sessions, admin):
    users = "/api/v1/users"
    role_id = client.post("/api/v1/roles", json={"name": "Staff"}).json()["data"]["id"]
    body = dict(username="tester", full_name="Test User", password="test-only", role_id=role_id)
    created = client.post(users, json=body)
    assert created.status_code == 201
    account = created.json()["data"]
    assert account["is_active"] and account["must_change_password"]
    assert client.post(users, json=body).status_code == 409
    assert client.delete("/api/v1/roles/" + role_id).status_code == 409
    path = users + "/" + account["id"]
    assert client.patch(path, json={"full_name": "New Name"}).status_code == 200
    assert client.get(path).json()["data"]["full_name"] == "New Name"
    params = dict(search="Name", role_id=role_id, is_active=True, page_size=1)
    page = client.get(users, params=params).json()["data"]
    assert page["pagination"]["total_items"] == 1
    assert page["items"][0]["username"] == "tester"
    with sessions() as db:
        user = db.scalar(select(User).where(User.username == "tester"))
        assert user.created_by == admin.id

    admin_token = client.cookies["access_token"]
    client.cookies.clear()
    credentials = dict(username="tester", password="test-only")
    assert client.post("/api/v1/auth/login", json=credentials).status_code == 200
    user_token = client.cookies["access_token"]
    refresh = client.cookies["refresh_token"]
    client.cookies.delete("access_token")
    client.cookies.set("access_token", admin_token)
    assert client.patch(path + "/status", json={"is_active": False}).status_code == 200
    client.cookies.set("access_token", user_token)
    assert client.get(users + "/me").status_code == 401
    assert client.post("/api/v1/auth/login", json=credentials).status_code == 401
    client.cookies.set("access_token", admin_token)
    assert client.patch(path + "/status", json={"is_active": True}).status_code == 200
    assert client.post("/api/v1/auth/refresh").status_code == 401
    with sessions() as db:
        assert db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh))).revoked_at
