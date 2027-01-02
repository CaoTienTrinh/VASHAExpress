"""Chọn bảng cần nạp khi khởi động hoặc bổ sung các mã còn thiếu với --sync."""
import argparse
import os
from pathlib import Path

from psycopg import Error as PostgresError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from database.scripts import load_lade


def initialize(root: Path, year: int, sync: bool = False) -> None:
    """Mặc định chỉ nạp bảng trống. Với --sync, bổ sung mã còn thiếu ở cả hai bảng."""
    if not 1 <= year <= 9999:
        raise ValueError("Năm phải nằm trong khoảng 1–9999")

    inputs = []
    with load_lade.get_loader_engine().connect() as db:
        for kind, table in load_lade.TABLES.items():
            if not sync and db.scalar(text(f"SELECT EXISTS (SELECT 1 FROM {table.name})")):
                print(f"{table.name} đã có dữ liệu, bỏ qua. Dùng --sync để bổ sung.")
                continue
            folder = root / kind
            files = sorted(p for p in folder.glob("*") if p.suffix.lower() == ".csv")
            if not files:
                raise ValueError(f"Không tìm thấy {folder}/{kind}_*.csv")
            for path in files:
                if load_lade.table_for(path) is not table:
                    raise ValueError(f"{path}: sai thư mục cho loại đơn hàng")
                inputs.append((path, table))
    if inputs:
        load_lade.load_files(inputs, year)
    print("Operational đã có dữ liệu trong cả hai bảng.")


def main() -> None:
    """Đọc năm từ biến môi trường và báo mã lỗi cho Compose nếu khởi tạo thất bại."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sync", action="store_true", help="Đọc lại CSV, chỉ thêm order_id còn thiếu")
    args = parser.parse_args()
    try:
        initialize(Path("data"), int(os.getenv("LADE_DATA_YEAR") or "2022"), args.sync)
    except (ValueError, OSError, PostgresError, SQLAlchemyError) as exc:
        parser.exit(1, f"Không thể khởi tạo Operational: {exc}\n")


if __name__ == "__main__":
    main()
