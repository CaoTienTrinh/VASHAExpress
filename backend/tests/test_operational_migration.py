"""Kiểm tra migration tạo bảng đơn hàng khớp với ORM và có thể lùi về revision nền."""
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.db import session
from app.models.operational import OperationalBase


def test_operational_upgrade_and_downgrade(monkeypatch):
    engine = create_engine("sqlite://")
    monkeypatch.setattr(session, "operational_engine", engine)
    config = Config("alembic.ini", ini_section="operational")
    expected = {"pickup_orders": 19, "delivery_orders": 17}
    assert set(OperationalBase.metadata.tables) == set(expected)
    try:
        # Nâng từ revision nền rồi hạ về cùng revision để kiểm tra các bảng được gỡ.
        command.upgrade(config, "887e48d1f496")
        command.upgrade(config, "4875631bba56")
        schema = inspect(engine)
        assert set(schema.get_table_names()) == {"alembic_version", *expected}
        for name, count in expected.items():
            columns = schema.get_columns(name)
            assert len(columns) == count
            assert [c["name"] for c in columns] == list(OperationalBase.metadata.tables[name].columns.keys())
            assert schema.get_pk_constraint(name)["constrained_columns"] == ["order_id"]
            assert columns[0]["default"] is None
        command.downgrade(config, "887e48d1f496")
        assert inspect(engine).get_table_names() == ["alembic_version"]
    finally:
        engine.dispose()
