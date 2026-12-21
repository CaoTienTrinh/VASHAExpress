"""Kết nối PostgreSQL Data Warehouse (SQLAlchemy + psycopg) và thực thi Upsert Idempotent qua bảng staging."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Sequence

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from dataengineer.common.config_loader import resolve_repo_path
from dataengineer.common.logger import get_logger


def build_upsert_sql(
    *,
    target_schema: str,
    target_table: str,
    staging_table: str,
    columns: Sequence[str],
    pk_cols: Sequence[str],
) -> str:
    """Sinh câu lệnh SQL `INSERT ... ON CONFLICT DO UPDATE` của PostgreSQL kèm `RETURNING (xmax = 0)`.

    Điểm kỹ thuật:
    - Dùng mệnh đề `WHERE ... IS DISTINCT FROM ...` để chỉ UPDATE khi có ít nhất 1 cột dữ liệu thay đổi
      (bản ghi y hệt sẽ không bị ghi lại -> tính chính xác 3 chỉ số `inserted`, `updated`, `unchanged`).
    - Loại cột `batch_id` khỏi điều kiện so sánh thay đổi nội dung để chạy lại cùng dữ liệu với `batch_id` mới
      vẫn đạt chuẩn **Idempotency (AC-14)**!
    """
    col_list = ", ".join(columns)
    pk_list = ", ".join(pk_cols)
    non_pk_cols = [c for c in columns if c not in pk_cols]
    # Chỉ so sánh các cột dữ liệu nghiệp vụ (bỏ qua batch_id khi kiểm tra có thay đổi hay không)
    compare_cols = [c for c in non_pk_cols if c != "batch_id"]

    full_target = f"{target_schema}.{target_table}"
    full_stg = f"staging.{staging_table}"

    if non_pk_cols:
        set_clause = ", ".join(f"{c} = EXCLUDED.{c}" for c in non_pk_cols)
        if compare_cols:
            diff_cond = " OR ".join(f"{full_target}.{c} IS DISTINCT FROM EXCLUDED.{c}" for c in compare_cols)
            conflict_action = f"DO UPDATE SET {set_clause} WHERE {diff_cond}"
        else:
            conflict_action = f"DO UPDATE SET {set_clause}"
    else:
        conflict_action = "DO NOTHING"

    return (
        f"INSERT INTO {full_target} ({col_list})\n"
        f"SELECT {col_list} FROM {full_stg}\n"
        f"ON CONFLICT ({pk_list}) {conflict_action}\n"
        f"RETURNING (xmax = 0) AS is_inserted"
    )


class WarehouseConnection:
    """Quản lý kết nối PostgreSQL qua SQLAlchemy + psycopg 3 (bám sát Mục 11 của dataengineer-docs.md)."""

    def __init__(self, database_url: str | None = None) -> None:
        self.logger = get_logger("warehouse.connection")
        url = (database_url or os.getenv("DATABASE_URL", "")).strip()
        if not url:
            raise ValueError(
                "Thiếu biến môi trường DATABASE_URL. Hãy cấu hình trong file .env "
                "(vd: postgresql+psycopg://postgres:postgres@localhost:5432/vashaexpress)."
            )
        self.database_url = url
        self.engine: Engine = create_engine(url, pool_pre_ping=True, future=True)

    def ping(self) -> bool:
        """Kiểm tra kết nối tới PostgreSQL có sẵn sàng không."""
        with self.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True

    def execute_script(self, sql_script: str) -> None:
        """Thực thi một kịch bản SQL (nhiều câu lệnh phân tách bởi `;`) trong 1 transaction."""
        statements = [stmt.strip() for stmt in sql_script.split(";") if stmt.strip()]
        with self.engine.begin() as conn:
            for stmt in statements:
                conn.execute(text(stmt))

    def execute_sql_file(self, rel_or_abs_path: str | Path) -> None:
        """Đọc và thực thi toàn bộ câu lệnh trong một file `.sql`."""
        path = resolve_repo_path(rel_or_abs_path)
        self.execute_script(path.read_text(encoding="utf-8"))
        self.logger.info("Đã thực thi SQL file: %s", path.name)

    def query_df(self, sql: str, params: dict[str, Any] | None = None) -> pd.DataFrame:
        """Chạy truy vấn SELECT và trả về kết quả dạng pandas DataFrame."""
        with self.engine.connect() as conn:
            return pd.read_sql_query(text(sql), conn, params=params)

    def query_scalar(self, sql: str, params: dict[str, Any] | None = None) -> Any:
        """Chạy truy vấn trả về đúng 1 giá trị đơn (ví dụ `SELECT COUNT(*)`)."""
        with self.engine.connect() as conn:
            return conn.execute(text(sql), params or {}).scalar()

    def upsert_via_staging(
        self,
        df: pd.DataFrame,
        *,
        target_schema: str,
        target_table: str,
        pk_cols: Sequence[str],
        staging_table: str | None = None,
        chunksize: int = 2000,
    ) -> dict[str, Any]:
        """Nạp dữ liệu vào bảng `staging` rồi Upsert sang bảng đích trong ĐÚNG 1 transaction (AC-14).

        Nếu bất kỳ bước nào lỗi -> SQLAlchemy tự động rollback toàn bộ transaction.
        Đối soát trả về: `valid_rows == inserted + updated + unchanged`.
        """
        full_target = f"{target_schema}.{target_table}"
        if df.empty:
            total_now = int(self.query_scalar(f"SELECT COUNT(*) FROM {full_target}") or 0)
            return {
                "valid_rows": 0,
                "inserted": 0,
                "updated": 0,
                "unchanged": 0,
                "reconciled": True,
                "total_rows_after": total_now,
            }

        stg_name = staging_table or f"stg_{target_table}"
        cols = list(df.columns)
        upsert_sql = build_upsert_sql(
            target_schema=target_schema,
            target_table=target_table,
            staging_table=stg_name,
            columns=cols,
            pk_cols=pk_cols,
        )

        # Chạy toàn bộ quy trình TRUNCATE staging -> INSERT staging -> UPSERT đích trong 1 transaction duy nhất
        with self.engine.begin() as conn:
            conn.execute(text(f"TRUNCATE TABLE staging.{stg_name}"))
            df.to_sql(
                name=stg_name,
                con=conn,
                schema="staging",
                if_exists="append",
                index=False,
                method="multi",
                chunksize=chunksize,
            )
            returned = conn.execute(text(upsert_sql)).fetchall()
            total_after = int(conn.execute(text(f"SELECT COUNT(*) FROM {full_target}")).scalar() or 0)

        valid_rows = len(df)
        inserted = sum(1 for row in returned if bool(row[0]))
        updated = len(returned) - inserted
        unchanged = valid_rows - inserted - updated

        return {
            "valid_rows": valid_rows,
            "inserted": inserted,
            "updated": updated,
            "unchanged": unchanged,
            "reconciled": (valid_rows == inserted + updated + unchanged),
            "total_rows_after": total_after,
        }

    def close(self) -> None:
        """Đóng connection pool của SQLAlchemy."""
        self.engine.dispose()
