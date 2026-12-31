"""Nạp CSV LaDe vào PostgreSQL Operational từ thư mục backend."""
import argparse
import csv
import math
import re
from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from psycopg import Error as PostgresError
from psycopg import sql
from sqlalchemy import BigInteger, DateTime, Double, Table
from sqlalchemy.exc import SQLAlchemyError

from app.models.operational import DeliveryOrder, PickupOrder

TABLES = {"delivery": DeliveryOrder.__table__, "pickup": PickupOrder.__table__}
SOURCE_ZONE = ZoneInfo("Asia/Shanghai")
CLOCK_FORMAT = re.compile(r"[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}")


def parse_value(column, raw: str, year: int):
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
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        try:
            header = reader.fieldnames or []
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
    kind, _, name = path.stem.partition("_")
    if path.suffix.lower() != ".csv" or kind not in TABLES or not name:
        raise ValueError(f"{path}: cần tên pickup_*.csv hoặc delivery_*.csv")
    return TABLES[kind]


def load_files(inputs: list[tuple[Path, Table]], year: int) -> list[int]:
    from app.db.session import operational_engine

    if operational_engine is None or operational_engine.url.drivername != "postgresql+psycopg":
        raise ValueError("Cần cấu hình Operational Database PostgreSQL với driver psycopg")

    connection = operational_engine.raw_connection()
    try:
        database = connection.driver_connection
        counts = []
        with database.transaction(), database.cursor() as cursor:
            for path, table in inputs:
                columns = sql.SQL(", ").join(map(sql.Identifier, table.columns.keys()))
                statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
                    sql.Identifier(table.name), columns
                )
                try:
                    with cursor.copy(statement) as copy:
                        count = 0
                        for record in read_orders(path, table, year):
                            copy.write_row(record)
                            count += 1
                    counts.append(count)
                except PostgresError as exc:
                    detail = exc.diag.message_primary or str(exc)
                    if exc.diag.context:
                        detail = f"{detail}. {exc.diag.context}"
                    raise ValueError(f"{path}: {detail}") from exc
        return counts
    finally:
        connection.close()


def main() -> None:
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
            counts = load_files(inputs, args.year)
    except (ValueError, OSError, PostgresError, SQLAlchemyError) as exc:
        parser.exit(1, f"{exc}\n")

    action = "Đã kiểm tra" if args.check else "Đã nạp"
    for (path, table), count in zip(inputs, counts, strict=True):
        print(f"{action} {count:,} dòng từ {path} ({table.name})")


if __name__ == "__main__":
    main()
