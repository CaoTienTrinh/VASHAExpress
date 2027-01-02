"""Kiểm thử đọc CSV, xử lý mã trùng và hoàn tác khi nạp nhiều file LaDe."""

import csv

import pytest
from sqlalchemy import create_engine, text

from app.models.operational import OperationalBase
from database.scripts import load_lade
from database.scripts.load_lade import TABLES, load_files, read_orders


@pytest.fixture
def operational(temporary_postgres_url, monkeypatch):
    """Chuyển loader sang PostgreSQL tạm và dọn các bảng sau mỗi ca kiểm thử."""
    engine = create_engine(temporary_postgres_url)
    OperationalBase.metadata.create_all(engine)
    monkeypatch.setattr(load_lade, "get_loader_engine", lambda: engine)
    try:
        yield engine
    finally:
        OperationalBase.metadata.drop_all(engine)
        engine.dispose()


def write_csv(root, kind, *rows):
    """Tạo CSV mẫu có tên file và tiêu đề khớp với loại đơn hàng."""
    folder = root / kind
    folder.mkdir(exist_ok=True)
    path = folder / f"{kind}_test.csv"
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=TABLES[kind].columns.keys())
        writer.writeheader()
        writer.writerows(rows)
    return path, TABLES[kind]


def test_independent_order_ids_and_replay(operational, tmp_path):
    """Hai bảng có thể trùng mã. Nạp lại phải giữ dòng cũ và thêm được mã mới."""
    originals = [write_csv(tmp_path, k, dict(order_id=1, city=k), dict(order_id=1, city="dup"))
                 for k in TABLES]
    load_files(originals, 2026)
    load_files(originals, 2026)
    changed = [write_csv(tmp_path, k, dict(order_id=1, city="new"), dict(order_id=2))
               for k in TABLES]
    load_files(changed, 2026)
    with operational.connect() as conn:
        for kind, table in TABLES.items():
            assert conn.execute(text(
                f"SELECT order_id, city FROM {table.name} ORDER BY order_id"
            )).all() == [(1, kind), (2, None)]


@pytest.mark.parametrize("row", [dict(order_id="invalid"), dict(order_id=2, pickup_time="02-30 12:00:00"), None])
def test_rollback_all_files(operational, tmp_path, row):
    """File thứ hai lỗi hoặc chỉ có tiêu đề thì dữ liệu file đầu cũng phải được hoàn tác."""
    first = write_csv(tmp_path, "delivery", dict(order_id=1))
    second = write_csv(tmp_path, "pickup", *([row] if row else []))
    with pytest.raises(ValueError, match="pickup_test.csv"):
        load_files([first, second], 2026)
    with operational.connect() as conn:
        assert not conn.scalar(text("SELECT EXISTS (SELECT FROM delivery_orders)"))


def test_missing_header(tmp_path):
    """Từ chối CSV thiếu cột bắt buộc trong tiêu đề."""
    path = tmp_path / "delivery_test.csv"
    path.write_text("order_id\n1\n")
    with pytest.raises(ValueError, match="header"):
        list(read_orders(path, TABLES["delivery"], 2026))
