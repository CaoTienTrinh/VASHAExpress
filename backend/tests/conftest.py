"""Mặc định chạy SQLite trong bộ nhớ. TEST_DATABASE_URL dùng PostgreSQL với schema riêng."""
import os
import secrets
import uuid
from datetime import timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateSchema, DropSchema

# Cách ly cấu hình ứng dụng khỏi database và khóa JWT của môi trường phát triển.
os.environ.update(
    DATABASE_URL="sqlite://",
    JWT_SECRET=secrets.token_hex(32),
    ALLOWED_ORIGINS='["http://testserver"]',
    COOKIE_SECURE="false",
    SEED_ADMIN_USERNAME="admin",
    SEED_ADMIN_PASSWORD=secrets.token_hex(12),
)

from app.core.security import create_access_token
from app.db import seed
from app.db.session import get_db
from app.main import app
from app.models.account import Base, RefreshToken, User


def restore_utc(record, context):
    # SQLite bỏ thông tin múi giờ khi đọc TIMESTAMPTZ.
    record.expires_at = record.expires_at.replace(tzinfo=timezone.utc)
    record.created_at = record.created_at.replace(tzinfo=timezone.utc)


@pytest.fixture
def engine():
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        schema = "test_accounts_" + uuid.uuid4().hex
        db = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
        assert db.dialect.name == "postgresql"
        with db.begin() as conn:
            conn.execute(CreateSchema(schema))
        try:
            script = Path(__file__).resolve().parents[1] / "database/scripts/001_create_account_schema.sql"
            with db.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
                conn.exec_driver_sql(script.read_text())
            yield db
        finally:
            with db.begin() as conn:
                conn.execute(DropSchema(schema, cascade=True))
            db.dispose()
        return

    db = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(db, "connect")
    def configure(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")
        conn.create_function("gen_random_uuid", 0, lambda: uuid.uuid4().hex)
        conn.create_function("pg_advisory_xact_lock", 1, lambda key: 1)

    Base.metadata.create_all(db)
    event.listen(RefreshToken, "load", restore_utc)
    try:
        yield db
    finally:
        event.remove(RefreshToken, "load", restore_utc)
        db.dispose()


@pytest.fixture
def sessions(engine, monkeypatch):
    factory = sessionmaker(engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(seed, "SessionLocal", factory)
    seed.main()
    return factory


@pytest.fixture
def client(sessions):
    def db_override():
        with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = db_override
    try:
        with TestClient(app, headers={"Origin": "http://testserver"}) as http:
            yield http
    finally:
        app.dependency_overrides.pop(get_db)


@pytest.fixture
def admin(client, sessions):
    with sessions() as db:
        actor = db.scalar(select(User))
        actor.must_change_password = False
        db.commit()
        client.cookies.set("access_token", create_access_token(actor.id).value)
    return actor
