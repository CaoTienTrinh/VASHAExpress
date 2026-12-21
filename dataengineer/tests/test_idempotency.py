"""Kiểm thử nghiệm thu AC-03 (Multi-format), AC-04 (Raw Checksum), AC-09 (Failure Isolation), AC-13 (Extensibility) & AC-14 (Idempotency)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from dataengineer.common.base_collector import BaseCollector, RawBatchResult
from dataengineer.common.batch import generate_batch_id
from dataengineer.common.config_loader import load_contract
from dataengineer.common.metadata import verify_raw_checksum
from dataengineer.pipeline_2_external.parsers import (
    parse_csv_bytes,
    parse_html_tables_and_links,
    parse_json_bytes,
    parse_parquet_bytes,
)
from dataengineer.processing.transformation import transform_dataset
from dataengineer.raw_storage.writer import RawStorageWriter
from dataengineer.warehouse import WarehouseConnection, WarehouseLoader


class _CustomPlugInCollector(BaseCollector):
    """Minh họa AC-13 (Extensibility): thêm nguồn mới kế thừa BaseCollector mà không sửa code nguồn cũ."""

    def collect(self, *, sample: bool = True) -> list[RawBatchResult]:
        writer = RawStorageWriter(self.contract)
        df = pd.DataFrame(
            [
                {
                    "osm_type": "node",
                    "osm_id": 999001,
                    "city_std": "Yantai",
                    "latitude": 37.50,
                    "longitude": 121.42,
                    "place_name": "Plugin Test Hub",
                    "category": "amenity",
                    "subcategory": "post_office",
                }
            ]
        )
        return [
            writer.write_bytes_batch(
                batch_id=generate_batch_id("custom_plugin"),
                pipeline_id="pipeline_2",
                source_name="custom_plugin",
                source_type="public_api",
                dataset_group="geographic_data",
                raw_bytes=b'{"elements": [{"id": 999001}]}',
                original_filename="response.json",
                record_count=len(df),
                extracted_df=df,
                extracted_filename="places.parquet",
            )
        ]


def test_multiformat_parsers_ac03(tmp_path: Path) -> None:
    """Kiểm chứng AC-03: hỗ trợ đọc chuẩn 4 định dạng JSON, CSV, Parquet và HTML."""
    assert parse_json_bytes(b'{"city": "Yantai", "count": 5}')["count"] == 5

    df_csv = parse_csv_bytes(b"id,city\n1,Jilin\n2,Chongqing\n")
    assert len(df_csv) == 2

    pq_file = tmp_path / "sample.parquet"
    df_csv.to_parquet(pq_file, index=False)
    assert len(parse_parquet_bytes(pq_file.read_bytes())) == 2

    html_parsed = parse_html_tables_and_links(
        b"<html><head><title>City Table</title></head><body>"
        b"<table><tr><th>City</th></tr><tr><td>Yantai</td></tr></table>"
        b"<a href='https://example.com'>Ref</a></body></html>"
    )
    assert html_parsed["title"] == "City Table"
    assert html_parsed["table_count"] == 1
    assert html_parsed["link_count"] == 1


def test_raw_storage_immutability_and_extensibility_ac04_ac13(tmp_path: Path) -> None:
    """Kiểm chứng AC-04 (SHA-256 không đổi, cấm ghi đè original/) và AC-13 (mở rộng collector mới)."""
    base_contract = load_contract()
    test_contract = dict(base_contract)
    test_contract["storage_paths"] = dict(base_contract["storage_paths"])
    test_contract["storage_paths"]["raw_storage_dir"] = str(tmp_path / "raw_storage")

    collector = _CustomPlugInCollector(
        {"source_name": "custom_plugin", "pipeline_id": "pipeline_2", "source_type": "public_api"},
        test_contract,
    )
    batches = collector.collect(sample=True)
    assert len(batches) == 1
    batch = batches[0]
    assert batch.status == "stored"
    assert verify_raw_checksum(batch.batch_dir) is True

    # Cố ý sửa file gốc trong original/ -> verify_raw_checksum phải phát hiện được ngay (False)
    assert batch.original_file is not None
    batch.original_file.write_bytes(b'{"tampered": true}')
    assert verify_raw_checksum(batch.batch_dir) is False


def _make_delivery_batch(start_id: int, end_id: int, batch_id: str, contract: dict[str, Any]) -> pd.DataFrame:
    """Tạo DataFrame delivery hợp lệ đã qua Transformation cho test Idempotency (AC-14)."""
    rows = [
        {
            "order_id": f"idem_test_{i}",
            "region_id": "31",
            "city": "Jilin",
            "courier_id": "501",
            "lng": "126.551",
            "lat": "43.838",
            "aoi_id": "101",
            "aoi_type": "14",
            "accept_time": "06-01 08:00:00",
            "accept_gps_lng": "126.549",
            "accept_gps_lat": "43.837",
            "delivery_time": "06-01 09:30:00",
            "delivery_gps_lng": "126.551",
            "delivery_gps_lat": "43.838",
            "ds": "0601",
        }
        for i in range(start_id, end_id + 1)
    ]
    return transform_dataset(
        pd.DataFrame(rows),
        dataset_type="delivery",
        contract=contract,
        batch_id=batch_id,
        source_file="idempotency_test.csv",
    ).transformed_df


def test_postgresql_upsert_idempotency_ac14() -> None:
    """Kiểm chứng đúng kịch bản docs/dataengineer-docs.md §12 trên PostgreSQL:
    Lần 1 nạp 1.000 dòng -> Lần 2 nạp lại 800 dòng cũ + 200 dòng mới -> tổng đúng 1.200 dòng duy nhất.
    (Tự động skip nếu chưa bật container PostgreSQL 19 qua `docker compose up -d`).
    """
    db_url = os.getenv("DATABASE_URL", "").strip()
    if not db_url:
        pytest.skip("Chưa cấu hình DATABASE_URL trong .env")

    try:
        conn = WarehouseConnection(db_url)
        conn.ping()
    except Exception as exc:
        pytest.skip(f"PostgreSQL chưa sẵn sàng (chạy `docker compose up -d` trước): {exc}")

    contract = load_contract()
    loader = WarehouseLoader(conn, contract)
    loader.initialize_schema()

    try:
        # Dọn riêng các dòng test (order_id bắt đầu bằng 'idem_test_') trước khi đo
        conn.execute_script("DELETE FROM source_lade.delivery_data WHERE order_id LIKE 'idem_test_%'")

        # Lần 1: Nạp 1.000 dòng (1..1000)
        df_first = _make_delivery_batch(1, 1000, "b_idem_1", contract)
        rep1 = loader.load_validated_batch(
            df_first,
            batch_id="b_idem_1",
            target_schema="source_lade",
            target_table="delivery_data",
            pk_cols=["city_std", "order_id"],
        )
        assert rep1["status"] == "loaded"
        assert rep1["inserted"] == 1000
        assert rep1["updated"] == 0
        assert rep1["unchanged"] == 0

        # Lần 2: Nạp 800 dòng cũ (201..1000) + 200 dòng mới (1001..1200)
        df_second = _make_delivery_batch(201, 1200, "b_idem_2", contract)
        rep2 = loader.load_validated_batch(
            df_second,
            batch_id="b_idem_2",
            target_schema="source_lade",
            target_table="delivery_data",
            pk_cols=["city_std", "order_id"],
        )
        assert rep2["status"] == "loaded"
        assert rep2["inserted"] == 200
        assert rep2["updated"] == 0
        assert rep2["unchanged"] == 800
        assert rep2["reconciled"] is True

        # Tổng số bản ghi test duy nhất trong PostgreSQL phải đúng 1.200
        total_test_rows = int(
            conn.query_scalar("SELECT COUNT(*) FROM source_lade.delivery_data WHERE order_id LIKE 'idem_test_%'")
        )
        assert total_test_rows == 1200
    finally:
        # Dọn sạch dữ liệu test để không ảnh hưởng dữ liệu thật trong Data Warehouse
        conn.execute_script("DELETE FROM source_lade.delivery_data WHERE order_id LIKE 'idem_test_%'")
        conn.close()
