"""Kiểm thử khởi tạo Operational và quyền đọc dữ liệu của DE."""

import psycopg
import pytest
from sqlalchemy import text

from database.scripts.init_operational import initialize
from database.scripts.setup_de_reader import provision
from test_data_loader import operational, write_csv


@pytest.mark.parametrize("existing", ["delivery", "pickup", None])
def test_auto_then_sync(operational, tmp_path, existing):
    """Kiểm tra nạp tự động và --sync khi một hoặc cả hai bảng còn trống."""
    if existing:
        with operational.begin() as conn:
            conn.execute(text(f"INSERT INTO {existing}_orders (order_id) VALUES (42)"))
    for kind in ("delivery", "pickup"):
        write_csv(tmp_path, kind, dict(order_id=1))
    initialize(tmp_path, 2026)
    # Thư mục không tồn tại giúp phát hiện việc đọc lại CSV khi cả hai bảng đã có dữ liệu.
    initialize(tmp_path / "absent", 2026)
    with operational.connect() as conn:
        for kind in ("delivery", "pickup"):
            assert conn.scalar(text(f"SELECT order_id FROM {kind}_orders")) == (42 if kind == existing else 1)
    initialize(tmp_path, 2026, sync=True)
    with operational.connect() as conn:
        for kind in ("delivery", "pickup"):
            assert conn.scalar(text(f"SELECT count(*) FROM {kind}_orders")) == 1 + (kind == existing)


def test_missing_csv(operational, tmp_path):
    """Thiếu CSV pickup thì chưa được nạp delivery vào bảng trống."""
    write_csv(tmp_path, "delivery", dict(order_id=1))
    with pytest.raises(ValueError, match="pickup"):
        initialize(tmp_path, 2026)
    with operational.connect() as conn:
        assert not conn.scalar(text("SELECT EXISTS (SELECT FROM delivery_orders)"))


def test_reader_permissions(operational):
    """Cấp quyền lặp lại vẫn phải chặn ghi và từ chối sửa tài khoản postgres."""
    with operational.connect() as db, db.connection.driver_connection.cursor() as cur:
        conn = cur.connection
        provision(conn, "test_loader", "loader", "operational")
        for _ in range(2):
            provision(conn, "test_reader", "a'b", "reader")
        with pytest.raises(ValueError):
            provision(conn, "postgres", "bad", "reader")
        with conn.transaction():
            cur.execute("SET LOCAL ROLE test_reader")
            for table in ("delivery_orders", "pickup_orders"):
                cur.execute(f"SELECT * FROM {table}")
                # Mỗi lệnh có savepoint riêng để lỗi từ chối quyền không ảnh hưởng lệnh kế tiếp.
                for statement in (
                    f"INSERT INTO {table} (order_id) VALUES (1)",
                    f"UPDATE {table} SET city = 'test'",
                    f"DELETE FROM {table}",
                    f"TRUNCATE {table}",
                ):
                    with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
                        cur.execute(statement)
