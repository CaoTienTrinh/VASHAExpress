"""Task 7 (Warehouse Loader) — Khởi tạo DDL/Views, ghi metadata và nạp Valid Dataset vào PostgreSQL an toàn transaction."""

from __future__ import annotations

from typing import Any, Sequence

import pandas as pd
from sqlalchemy import text

from dataengineer.common.logger import get_logger
from dataengineer.warehouse.connection import WarehouseConnection
from dataengineer.warehouse.load_report import build_load_report, write_load_report

# Thứ tự chạy DDL & Views chuẩn khi khởi tạo Data Warehouse
DDL_FILES: tuple[str, ...] = (
    "dataengineer/sql/ddl/01_schemas.sql",
    "dataengineer/sql/ddl/02_lade_tables.sql",
    "dataengineer/sql/ddl/03_external_tables.sql",
    "dataengineer/sql/ddl/04_metadata_tables.sql",
    "dataengineer/sql/ddl/05_staging_tables.sql",
)

VIEW_FILES: tuple[str, ...] = (
    "dataengineer/sql/views/lade_weather_combined.sql",
    "dataengineer/sql/views/lade_osm_combined.sql",
)


class WarehouseLoader:
    """Điều phối việc khởi tạo schema, cập nhật metadata và nạp dữ liệu hợp lệ vào PostgreSQL (AC-08, AC-14)."""

    def __init__(self, conn: WarehouseConnection, contract: dict[str, Any]) -> None:
        self.conn = conn
        self.contract = contract
        self.logger = get_logger("warehouse.loader")

    def initialize_schema(self) -> None:
        """Tạo toàn bộ schema, bảng đích, bảng metadata, bảng staging và các SQL View kết hợp."""
        for sql_file in DDL_FILES:
            self.conn.execute_sql_file(sql_file)
        for view_file in VIEW_FILES:
            self.conn.execute_sql_file(view_file)
        self.logger.info("Đã khởi tạo hoàn chỉnh schema, bảng và views trong PostgreSQL Data Warehouse.")

    def register_data_source(
        self,
        *,
        source_name: str,
        pipeline_id: str,
        source_type: str,
        description: str,
    ) -> None:
        """Đăng ký (hoặc cập nhật) nguồn dữ liệu trong bảng `metadata.data_sources`."""
        sql = """
            INSERT INTO metadata.data_sources (source_name, pipeline_id, source_type, description, updated_at)
            VALUES (:source_name, :pipeline_id, :source_type, :description, CURRENT_TIMESTAMP)
            ON CONFLICT (source_name) DO UPDATE SET
                pipeline_id = EXCLUDED.pipeline_id,
                source_type = EXCLUDED.source_type,
                description = EXCLUDED.description,
                updated_at  = CURRENT_TIMESTAMP
        """
        with self.conn.engine.begin() as conn:
            conn.execute(
                text(sql),
                {
                    "source_name": source_name,
                    "pipeline_id": pipeline_id,
                    "source_type": source_type,
                    "description": description,
                },
            )

    def upsert_ingestion_batch(
        self,
        *,
        batch_id: str,
        pipeline_id: str,
        source_name: str,
        dataset_group: str,
        raw_path: str | None,
        checksum_sha256: str | None,
        record_count: int,
        status: str,
        error_message: str | None = None,
    ) -> None:
        """Ghi nhận hoặc cập nhật trạng thái batch trong `metadata.ingestion_batches` (AC-10)."""
        sql = """
            INSERT INTO metadata.ingestion_batches (
                batch_id, pipeline_id, source_name, dataset_group,
                raw_path, checksum_sha256, record_count, status, error_message, updated_at
            )
            VALUES (
                :batch_id, :pipeline_id, :source_name, :dataset_group,
                :raw_path, :checksum_sha256, :record_count, :status, :error_message, CURRENT_TIMESTAMP
            )
            ON CONFLICT (batch_id) DO UPDATE SET
                record_count  = EXCLUDED.record_count,
                status        = EXCLUDED.status,
                error_message = EXCLUDED.error_message,
                updated_at    = CURRENT_TIMESTAMP
        """
        with self.conn.engine.begin() as conn:
            conn.execute(
                text(sql),
                {
                    "batch_id": batch_id,
                    "pipeline_id": pipeline_id,
                    "source_name": source_name,
                    "dataset_group": dataset_group,
                    "raw_path": raw_path,
                    "checksum_sha256": checksum_sha256,
                    "record_count": int(record_count),
                    "status": status,
                    "error_message": error_message,
                },
            )

    def log_stage(
        self,
        *,
        batch_id: str,
        stage: str,
        status: str,
        rows_in: int = 0,
        rows_out: int = 0,
        rows_rejected: int = 0,
        message: str | None = None,
    ) -> None:
        """Ghi 1 dòng nhật ký thực thi bước xử lý vào bảng `metadata.ingestion_logs`."""
        sql = """
            INSERT INTO metadata.ingestion_logs (
                batch_id, stage, status, rows_in, rows_out, rows_rejected, message
            )
            VALUES (:batch_id, :stage, :status, :rows_in, :rows_out, :rows_rejected, :message)
        """
        with self.conn.engine.begin() as conn:
            conn.execute(
                text(sql),
                {
                    "batch_id": batch_id,
                    "stage": stage,
                    "status": status,
                    "rows_in": int(rows_in),
                    "rows_out": int(rows_out),
                    "rows_rejected": int(rows_rejected),
                    "message": message,
                },
            )

    def load_validated_batch(
        self,
        valid_df: pd.DataFrame,
        *,
        batch_id: str,
        target_schema: str,
        target_table: str,
        pk_cols: Sequence[str],
    ) -> dict[str, Any]:
        """Nạp Valid Dataset vào PostgreSQL qua staging + Upsert, tạo Load Report và cập nhật trạng thái batch."""
        full_target = f"{target_schema}.{target_table}"
        try:
            metrics = self.conn.upsert_via_staging(
                valid_df,
                target_schema=target_schema,
                target_table=target_table,
                pk_cols=pk_cols,
            )
            report = build_load_report(
                batch_id=batch_id,
                target_table=full_target,
                status="loaded",
                metrics=metrics,
            )
            write_load_report(self.contract, report)
            self.log_stage(
                batch_id=batch_id,
                stage="warehouse_load",
                status="loaded",
                rows_in=metrics["valid_rows"],
                rows_out=metrics["inserted"] + metrics["updated"],
                message=(
                    f"inserted={metrics['inserted']}, updated={metrics['updated']}, "
                    f"unchanged={metrics['unchanged']}, total={metrics['total_rows_after']}"
                ),
            )
            self.logger.info(
                "Đã nạp batch %s vào %s: inserted=%d, updated=%d, unchanged=%d (reconciled=%s)",
                batch_id,
                full_target,
                metrics["inserted"],
                metrics["updated"],
                metrics["unchanged"],
                metrics["reconciled"],
            )
            return report

        except Exception as exc:
            error_msg = f"Lỗi nạp batch {batch_id} vào {full_target} (đã rollback): {exc}"
            self.logger.exception(error_msg)
            report = build_load_report(
                batch_id=batch_id,
                target_table=full_target,
                status="failed",
                metrics={"valid_rows": len(valid_df)},
                error_message=error_msg,
            )
            write_load_report(self.contract, report)
            self.log_stage(
                batch_id=batch_id,
                stage="warehouse_load",
                status="failed",
                rows_in=len(valid_df),
                rows_out=0,
                message=error_msg,
            )
            return report
