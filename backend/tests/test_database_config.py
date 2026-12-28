"""Kiểm tra cách dựng URL, độ ưu tiên cấu hình và việc tách hai database."""
import pytest
from pydantic import ValidationError
from sqlalchemy import make_url

from app.core.config import Settings


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch):
    for key in Settings.model_fields:
        if key.startswith(("account_", "operational_")):
            monkeypatch.delenv(key.upper(), raising=False)


def settings(**kwargs):
    return Settings(_env_file=None, **kwargs)


def test_account_only():
    config = settings(account_db_username="account", account_db_password="secret")
    assert make_url(config.account_database_url).database == "vashaexpress_account"
    assert not config.operational_database_url


def test_independent_urls():
    config = settings(
        account_db_username="account", account_db_password="a:@/+#% ?",
        operational_db_host="warehouse", operational_db_port=5433,
        operational_db_username="orders", operational_db_password="b:@/+#% ?",
    )
    account = make_url(config.account_database_url)
    operational = make_url(config.operational_database_url)
    assert account.password == "a:@/+#% ?" and operational.password == "b:@/+#% ?"
    assert "a:@/" not in repr(config) and "b:@/" not in repr(config)
    assert account.host == "127.0.0.1" and operational.host == "warehouse"
    assert operational.port == 5433 and operational.database == "vashaexpress_operational"


@pytest.mark.parametrize("fields", [
    {}, {"account_db_username": "only_user"},
    {"account_database_url": "postgresql://host:70000/account"},
    {"account_database_url": "invalid"},
    {"account_database_url": "sqlite://", "operational_db_username": "only_user"},
    {"account_database_url": "sqlite://", "operational_db_password": "only_password"},
    {"account_database_url": "sqlite://", "operational_db_port": 0},
    {"account_database_url": "postgresql://a@HOST/data",
     "operational_database_url": "postgresql+psycopg://b@host:5432/data"},
])
def test_invalid_configuration(fields):
    with pytest.raises(ValidationError):
        settings(**fields)


def test_full_url_precedence():
    config = settings(
        account_database_url="postgresql://host/accounts", account_db_name="ignored",
        operational_database_url="postgresql+psycopg://host/orders", operational_db_name="ignored",
    )
    assert config.account_database_url == "postgresql+psycopg://host/accounts"
    assert config.operational_database_url == "postgresql+psycopg://host/orders"
