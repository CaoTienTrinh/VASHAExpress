"""Test tích hợp trên PostgreSQL thật. CẢNH BÁO: xóa sạch bảng tài khoản của DB test."""
import os

import pytest

TEST_URL = os.getenv("TEST_DATABASE_URL")
if not TEST_URL:
    pytest.exit("Hãy đặt TEST_DATABASE_URL trỏ tới một database dành riêng cho test", returncode=1)

os.environ.update({
    "DATABASE_URL": TEST_URL,
    "JWT_SECRET": "test-secret-" * 4,
    "COOKIE_SECURE": "false",
    "ALLOWED_ORIGINS": '["http://testserver"]',
    "SEED_ADMIN_USERNAME": "admin",
    "SEED_ADMIN_PASSWORD": "InitPass123",
})

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import seed  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402
from scripts import apply_schema  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    apply_schema.main()
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE refresh_tokens, role_permissions, users, permissions, roles CASCADE"))
    seed.main()


@pytest.fixture
def make_client():
    return lambda: TestClient(app, headers={"Origin": "http://testserver"})


def login(client, username, password):
    return client.post("/api/v1/auth/login", json={"username": username, "password": password})


@pytest.fixture
def admin(make_client):
    """Client của Admin đã đổi mật khẩu khởi tạo."""
    client = make_client()
    login(client, "admin", "InitPass123")
    client.patch("/api/v1/users/me/password",
                 json={"current_password": "InitPass123", "new_password": "AdminPass123"})
    assert login(client, "admin", "AdminPass123").status_code == 200
    return client
