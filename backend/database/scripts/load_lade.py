"""Nạp CSV LaDe vào PostgreSQL Operational từ thư mục backend."""
import argparse
import csv
import math
import re
from collections.abc import Iterator
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from psycopg import Error as PostgresError
from psycopg import sql
from sqlalchemy import BigInteger, DateTime, Double, Engine, Table, create_engine
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import OperationalSettings
from app.models.operational import DeliveryOrder, PickupOrder

TABLES = {"delivery": DeliveryOrder.__table__, "pickup": PickupOrder.__table__}
# Thời gian trong CSV LaDe không kèm năm hoặc múi giờ.
SOURCE_ZONE = ZoneInfo("Asia/Shanghai")
CLOCK_FORMAT = re.compile(r"[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}")


@lru_cache
def get_loader_engine() -> Engine:
    """Dùng chung kết nối Operational cho bước chọn bảng và nạp CSV trong một tiến trình."""
    url = OperationalSettings().operational_database_url
    if not url:
        raise ValueError("Thiếu cấu hình Operational Database")
    return create_engine(url, pool_pre_ping=True, hide_parameters=True, connect_args={"connect_timeout": 5})


def parse_value(column, raw: str, year: int):
    """Chuyển một ô CSV sang kiểu dữ liệu của cột đích."""
    value = raw.strip()
    if not value:
        if column.primary_key:
            raise ValueError("thiếu mã đơn hàng")
        return None
    if isinstance(column.type, DateTime):
        if not CLOCK_FORMAT.fullmatch(value):
            raise ValueError("cần định dạng MM-DD HH:MM:SS")
        return datetime.fromisoformat(f"{year:04d}-{value}").replace(tzinfo=SOURCE_ZONE)
    if isinstance(column.type, BigInteger):
        number = int(value)
        if not -(2**63) <= number < 2**63:
            raise ValueError("giá trị vượt phạm vi BIGINT")
        if column.name == "ds":
            # ds lưu tháng và ngày dạng MMDD. Chỉ kiểm tra ngày hợp lệ, vẫn lưu số gốc.
            date(year, *divmod(number, 100))
        return number
    if isinstance(column.type, Double):
        number = float(value)
        if math.isnan(number) and "_gps_" in column.name:
            return None
        if not math.isfinite(number):
            raise ValueError("cần giá trị số hữu hạn")
        return number
    if len(value) > column.type.length:
        raise ValueError(f"vượt quá {column.type.length} ký tự")
    return value


def read_orders(path: Path, table: Table, year: int) -> Iterator[tuple]:
    """Kiểm tra CSV và trả từng dòng theo thứ tự cột của bảng để dùng với COPY."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        try:
            header = reader.fieldnames or []
            # Ánh xạ tên cột đích sang tên trong CSV, kể cả file dùng package_id.
            source_names = {column.name: column.name for column in table.columns}
            if "order_id" not in header and "package_id" in header:
                source_names["order_id"] = "package_id"
            expected = set(source_names.values())
            if len(header) != len(set(header)):
                raise ValueError("header có tên cột trùng")
            if set(header) != expected:
                raise ValueError(
                    f"header không khớp bảng {table.name}. "
                    f"Thiếu {sorted(expected - set(header))}. "
                    f"Thừa {sorted(set(header) - expected)}."
                )
            for row in reader:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("số ô không khớp header")
                values = []
                for column in table.columns:
                    try:
                        values.append(parse_value(column, row[source_names[column.name]], year))
                    except ValueError as exc:
                        raise ValueError(f"cột {source_names[column.name]}: {exc}") from exc
                yield tuple(values)
        except (ValueError, csv.Error) as exc:
            raise ValueError(f"{path}, dòng {reader.line_num}: {exc}") from exc


def table_for(path: Path) -> Table:
    """Xác định bảng đích theo tiền tố delivery_ hoặc pickup_ của tên file."""
    kind, _, name = path.stem.partition("_")
    if path.suffix.lower() != ".csv" or kind not in TABLES or not name:
        raise ValueError(f"{path}: cần tên pickup_*.csv hoặc delivery_*.csv")
    return TABLES[kind]


def import_file(cursor, path: Path, table: Table, year: int) -> tuple[int, int]:
    """Nạp một file, trả về số dòng đã đọc và số dòng thực sự thêm vào bảng đích."""
    target = sql.Identifier(table.name)
    columns = sql.SQL(", ").join(map(sql.Identifier, table.columns.keys()))
    # COPY vào bảng tạm để INSERT xử lý order_id trùng riêng trong từng bảng đích.
    cursor.execute(sql.SQL("CREATE TEMP TABLE lade_stage (LIKE {}) ON COMMIT DROP").format(target))
    total = 0
    try:
        with cursor.copy(sql.SQL("COPY lade_stage ({}) FROM STDIN").format(columns)) as copy:
            for record in read_orders(path, table, year):
                copy.write_row(record)
                total += 1
        if not total:
            raise ValueError(f"{path}: CSV không có bản ghi")
        cursor.execute(sql.SQL(
            "INSERT INTO {} ({}) SELECT {} FROM lade_stage ON CONFLICT (order_id) DO NOTHING"
        ).format(target, columns, columns))
        inserted = cursor.rowcount
    except PostgresError as exc:
        raise ValueError(f"{path}: {exc.diag.message_primary or exc}") from exc
    # File tiếp theo dùng lại tên bảng tạm trước khi cả đợt được commit.
    cursor.execute("DROP TABLE pg_temp.lade_stage")
    return total, inserted


def load_files(inputs: list[tuple[Path, Table]], year: int) -> None:
    """Nạp cả đợt trong một giao dịch để có thể hoàn tác nếu bất kỳ file nào lỗi."""
    operational_engine = get_loader_engine()
    if operational_engine.url.drivername != "postgresql+psycopg":
        raise ValueError("Cần cấu hình Operational Database PostgreSQL với driver psycopg")

    connection = operational_engine.raw_connection()
    try:
        database = connection.driver_connection
        with database.transaction(), database.cursor() as cursor:
            for path, table in inputs:
                print(f"Đang nạp {path} vào {table.name}")
                total, inserted = import_file(cursor, path, table, year)
                print(f"{table.name}: đọc {total:,}, thêm {inserted:,}, bỏ qua {total-inserted:,}")
        print("Đã commit toàn bộ dữ liệu.")
    finally:
        connection.close()


def main() -> None:
    """Kiểm tra CSV tại chỗ với --check hoặc nạp các file được chỉ định."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", required=True, type=int, help="Năm của sự kiện LaDe")
    parser.add_argument("--check", action="store_true", help="Kiểm tra CSV mà không kết nối PostgreSQL")
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    if not 1 <= args.year <= 9999:
        parser.error("--year phải nằm trong khoảng 1–9999")

    try:
        inputs = [(path, table_for(path)) for path in args.files]
        if args.check:
            counts = [sum(1 for _ in read_orders(path, table, args.year)) for path, table in inputs]
        else:
            load_files(inputs, args.year)
            return
    except (ValueError, OSError, PostgresError, SQLAlchemyError) as exc:
        parser.exit(1, f"{exc}\n")

    for (path, table), count in zip(inputs, counts, strict=True):
        print(f"Đã kiểm tra {count:,} dòng từ {path} ({table.name})")


if __name__ == "__main__":
    main()
