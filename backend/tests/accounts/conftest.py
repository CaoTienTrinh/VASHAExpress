"""PostgreSQL integration tests with one isolated schema per test."""
import os

import pytest

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url


@pytest.fixture(scope="module")
def account_app():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL tests")
    if not (make_url(url).database or "").endswith("_test"):
        pytest.fail("TEST_DATABASE_URL must point to a dedicated *_test database")
    with pytest.MonkeyPatch.context() as env:
        env.setenv("DATABASE_URL", url)
        env.setenv("JWT_SECRET", "test-secret-" * 4)
        env.setenv("COOKIE_SECURE", "false")
        env.setenv("ALLOWED_ORIGINS", '["http://testserver"]')
        env.setenv("SEED_ADMIN_USERNAME", "admin")
        env.setenv("SEED_ADMIN_PASSWORD", "InitPass123")
        from app.core.config import get_settings
        from app.main import create_app
        get_settings.cache_clear()
        yield create_app()
        get_settings.cache_clear()


@pytest.fixture(autouse=True)
def fresh_db(account_app, monkeypatch):
    """Mỗi test dùng schema riêng và chỉ dọn schema do chính test tạo."""
    from scripts import seed_accounts as seed
    from app.persistence.session import engine, SessionLocal
    from scripts import apply_schema
    from app.core.config import get_settings
    from sqlalchemy import create_engine

    schema = "test_" + uuid4().hex
    url = get_settings().database_url
    assert engine.url == make_url(url)
    isolated = make_url(url).update_query_dict({"options": "-csearch_path=" + schema})
    test_engine = create_engine(isolated)
    with engine.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    try:
        monkeypatch.setattr(get_settings(), "database_url", isolated.render_as_string(hide_password=False))
        SessionLocal.configure(bind=test_engine)
        apply_schema.main()
        seed.main()
        yield
    finally:
        SessionLocal.configure(bind=engine)
        test_engine.dispose()
        with engine.begin() as conn:
            conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))


@pytest.fixture
def make_client(account_app):
    return lambda: TestClient(account_app, headers={"Origin": "http://testserver"})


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


@pytest.fixture
def session_factory(fresh_db):
    from app.persistence.session import SessionLocal

    return SessionLocal
