"""Kiểm tra Account và Operational dùng kết nối và vòng đời session riêng."""
import os
import runpy
from contextlib import closing

import pytest
from sqlalchemy import select, text

from app.core import config
from app.db import seed, session
from app.models import User


def test_engine_bindings_from_settings(monkeypatch, tmp_path):
    # Khởi tạo module riêng để kiểm tra cấu hình thật trước khi fixture thay Session.
    settings = config.Settings(
        _env_file=None,
        account_database_url=f"sqlite:///{tmp_path}/accounts.db",
        operational_database_url=f"sqlite:///{tmp_path}/orders.db",
    )
    monkeypatch.setattr(config, "DatabaseSettings", lambda: settings)
    bindings = runpy.run_path(session.__file__)
    try:
        with bindings["AccountSessionLocal"]() as accounts, bindings["OperationalSessionLocal"]() as orders:
            assert accounts.get_bind().url.database == str(tmp_path / "accounts.db")
            assert orders.get_bind().url.database == str(tmp_path / "orders.db")
            assert accounts.get_bind().pool is not orders.get_bind().pool
            accounts.execute(text("CREATE TABLE account_only (id INTEGER)"))
            accounts.commit()
            assert orders.scalar(text("SELECT count(*) FROM sqlite_master WHERE name='account_only'")) == 0
    finally:
        bindings["account_engine"].dispose()
        bindings["operational_engine"].dispose()


def test_separate_session_lifetimes(sessions, operational_engine):
    """Kiểm tra đóng session Account vẫn giữ transaction Operational hoạt động."""
    with closing(session.get_operational_db()) as orders:
        operational = next(orders)
        assert operational.get_bind() is operational_engine
        transaction = operational.begin()
        with closing(session.get_account_db()) as accounts:
            account = next(accounts)
            assert account.get_bind() is session.account_engine
            assert account.get_bind() is not operational.get_bind()
            assert account.scalar(select(User.username)) == "admin"
        assert not account.in_transaction()
        assert transaction.is_active and operational.scalar(text("SELECT 1")) == 1


def test_seed_only_touches_account(operational_engine, sessions, monkeypatch):
    def unexpected_connection():
        pytest.fail("Seed không được kết nối Operational")

    monkeypatch.setattr(operational_engine, "connect", unexpected_connection)
    seed.main()
    with sessions() as db:
        assert db.scalars(select(User.username)).all() == ["admin"]


def test_operational_optional(client, admin):
    with pytest.raises(session.OperationalUnavailable) as error:
        next(session.get_operational_db())
    assert error.value.status_code == 503
    assert client.get("/api/v1/users").status_code == 200


@pytest.mark.skipif(
    not (os.getenv("TEST_ACCOUNT_DATABASE_URL") and os.getenv("TEST_OPERATIONAL_DATABASE_URL")),
    reason="Cần cấu hình hai PostgreSQL database kiểm thử",
)
def test_postgres_targets(account_engine, operational_engine):
    for engine in (account_engine, operational_engine):
        with engine.connect() as conn:
            assert conn.scalar(text("SELECT current_database()")) == engine.url.database
    assert account_engine.url.database != operational_engine.url.database
