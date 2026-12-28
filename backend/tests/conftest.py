"""Mặc định chạy SQLite trong bộ nhớ. TEST_ACCOUNT_DATABASE_URL dùng PostgreSQL với schema riêng."""
import os
import secrets
import shlex
import shutil
import subprocess
import uuid
from datetime import timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateSchema, DropSchema

# Cách ly cấu hình ứng dụng khỏi database và khóa JWT của môi trường phát triển.
os.environ.update(
    ACCOUNT_DATABASE_URL="sqlite://",
    OPERATIONAL_DATABASE_URL="",
    OPERATIONAL_DB_USERNAME="",
    OPERATIONAL_DB_PASSWORD="",
    JWT_SECRET=secrets.token_hex(32),
    ALLOWED_ORIGINS='["http://testserver"]',
    COOKIE_SECURE="false",
    SEED_ADMIN_USERNAME="admin",
    SEED_ADMIN_PASSWORD=secrets.token_hex(12),
)

from app.core.security import create_access_token
from app.db import seed, session
from app.main import app
from app.models.account import Base, RefreshToken, User


def restore_utc(record, context):
    # SQLite bỏ thông tin múi giờ khi đọc TIMESTAMPTZ.
    record.expires_at = record.expires_at.replace(tzinfo=timezone.utc)
    record.created_at = record.created_at.replace(tzinfo=timezone.utc)


@pytest.fixture(scope="session")
def temporary_postgres_url():
    """Khởi động một PostgreSQL tạm qua Unix socket cho bài test cần hành vi khóa thật."""
    pg_config = shutil.which("pg_config")
    if pg_config is None:
        pytest.fail("Cần cài PostgreSQL server để chạy kiểm thử khóa Admin.", pytrace=False)
    bin_dir = Path(subprocess.check_output([pg_config, "--bindir"], text=True).strip())
    initdb = bin_dir / "initdb"
    pg_ctl = bin_dir / "pg_ctl"
    if not all(path.is_file() for path in (initdb, pg_ctl)):
        pytest.fail("Cần PostgreSQL server có initdb và pg_ctl.", pytrace=False)

    with TemporaryDirectory(prefix="vasha-pg-") as directory:
        data_dir = Path(directory) / "data"
        log_path = Path(directory) / "postgres.log"
        subprocess.run(
            [initdb, "-D", data_dir, "-U", "postgres", "-A", "trust", "--no-locale", "-E", "UTF8"],
            check=True,
        )
        control = [pg_ctl, "-D", data_dir]
        options = f"-c listen_addresses='' -k {shlex.quote(directory)}"
        result = subprocess.run([*control, "-l", log_path, "-o", options, "-w", "start"])
        if result.returncode:
            log = log_path.read_text() if log_path.exists() else ""
            pytest.fail(f"Không khởi động được PostgreSQL tạm.\n{log}", pytrace=False)
        try:
            yield URL.create(
                "postgresql+psycopg", username="postgres", database="postgres",
                query={"host": directory},
            )
        finally:
            subprocess.run([*control, "-m", "fast", "-w", "stop"], check=True)


@pytest.fixture
def account_engine(request):
    """Chuẩn bị Account Database kiểm thử bằng schema PostgreSQL riêng hoặc SQLite trong bộ nhớ."""
    url = os.getenv("TEST_ACCOUNT_DATABASE_URL")
    if not url and getattr(request, "param", None) == "postgresql":
        url = request.getfixturevalue("temporary_postgres_url")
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
        # Hàm giả giúp chạy luồng CRUD. Bài test đồng thời dùng khóa PostgreSQL thật.
        conn.create_function("pg_advisory_xact_lock", 1, lambda key: 1)

    Base.metadata.create_all(db)
    event.listen(RefreshToken, "load", restore_utc)
    try:
        yield db
    finally:
        event.remove(RefreshToken, "load", restore_utc)
        db.dispose()


@pytest.fixture
def sessions(account_engine, monkeypatch):
    """Chuyển API và seed sang cùng session factory kiểm thử rồi tạo dữ liệu mặc định."""
    factory = sessionmaker(account_engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(session, "account_engine", account_engine)
    monkeypatch.setattr(session, "AccountSessionLocal", factory)
    monkeypatch.setattr(seed, "AccountSessionLocal", factory)
    seed.main()
    return factory


@pytest.fixture
def operational_engine(monkeypatch):
    """Gắn engine Operational riêng vào module session trong thời gian chạy test."""
    url = os.getenv("TEST_OPERATIONAL_DATABASE_URL")
    if url:
        db = create_engine(url)
    else:
        db = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    factory = sessionmaker(db, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(session, "operational_engine", db)
    monkeypatch.setattr(session, "OperationalSessionLocal", factory)
    try:
        yield db
    finally:
        db.dispose()


@pytest.fixture
def client(sessions):
    """Tạo HTTP client với Origin hợp lệ cho các request kiểm thử thông thường."""
    with TestClient(app, headers={"Origin": "http://testserver"}) as http:
        yield http


@pytest.fixture
def admin(client, sessions):
    """Chuẩn bị Admin đã qua bước đổi mật khẩu và gắn access cookie cho client."""
    with sessions() as db:
        actor = db.scalar(select(User))
        actor.must_change_password = False
        db.commit()
        client.cookies.set("access_token", create_access_token(actor.id).value)
    return actor
