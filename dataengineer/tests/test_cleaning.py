"""Kiểm thử tự động cho Task 4 — Data Cleaning & đối soát số dòng tuyệt đối (AC-05)."""

from __future__ import annotations

from pathlib import Path
import pandas as pd

from dataengineer.common.config_loader import load_yaml, resolve_repo_path
from dataengineer.processing.cleaning import clean_dataset_with_rules


def _base_delivery_row(**overrides: object) -> dict[str, object]:
    """Tạo một dòng delivery mẫu hợp lệ để dễ ghi đè trường lỗi trong từng test case."""
    row: dict[str, object] = {
        "order_id": "2001",
        "region_id": "31",
        "city": "Jilin",
        "courier_id": "4849",
        "lng": "126.56526",
        "lat": "43.84112",
        "aoi_id": "94",
        "aoi_type": "14",
        "accept_time": "09-25 08:08:00",
        "accept_gps_time": "09-25 08:08:00",
        "accept_gps_lng": "126.56614",
        "accept_gps_lat": "43.87092",
        "delivery_time": "09-25 11:32:00",
        "delivery_gps_time": "09-25 11:32:00",
        "delivery_gps_lng": "126.56919",
        "delivery_gps_lat": "43.84248",
        "ds": "0925",
    }
    row.update(overrides)
    return row


def test_cleaning_reconciliation_and_error_rules() -> None:
    """Kiểm chứng AC-05: xử lý khoảng trắng, nullable_by_design, sai kiểu số, (0,0), trùng khóa và đối soát dòng."""
    lade_rules = load_yaml("dataengineer/configs/rules/lade_rules.yaml")

    df = pd.DataFrame(
        [
            # 1. Dòng hợp lệ nhưng thừa khoảng trắng và có NULL ở cột nullable_by_design (phải giữ)
            _base_delivery_row(order_id="1001", city="  Jilin  ", delivery_time="09-25 10:00:00", accept_gps_lng="NULL"),
            # 2. Bản trùng khóa (city, order_id) có delivery_time mới hơn -> phải giữ dòng này
            _base_delivery_row(order_id="1001", city="Jilin", delivery_time="09-25 10:30:00", accept_gps_lng=None),
            # 3. Thiếu trường bắt buộc order_id -> MISSING_REQUIRED_FIELD
            _base_delivery_row(order_id="   "),
            # 4. Sai kiểu số 'twenty' -> INVALID_NUMERIC_TYPE
            _base_delivery_row(order_id="1002", lng="twenty"),
            # 5. Tọa độ rác (0.0, 0.0) -> INVALID_DATA_VALUE
            _base_delivery_row(order_id="1003", lng="0.0", lat="0.0"),
        ]
    )

    res = clean_dataset_with_rules(df, rules_cfg=lade_rules, dataset_group="delivery")

    # Đối soát tuyệt đối: đầu vào = đã làm sạch + bị từ chối + bản trùng bị loại
    assert res.reconciled is True
    assert res.rows_input == 5
    assert res.rows_cleaned == 1
    assert res.rows_rejected == 3
    assert res.rows_duplicates_removed == 1

    # Kiểm tra kết quả làm sạch văn bản & giữ bản mới nhất
    cleaned = res.cleaned_df.iloc[0]
    assert cleaned["city"] == "Jilin"
    assert cleaned["delivery_time"] == "09-25 10:30:00"
    assert pd.isna(cleaned["accept_gps_lng"])

    # Kiểm tra đủ 3 mã lỗi trong rejected_df
    assert set(res.rejected_df["_rule_violated"]) == {
        "MISSING_REQUIRED_FIELD",
        "INVALID_NUMERIC_TYPE",
        "INVALID_DATA_VALUE",
    }


def test_cleaning_preserves_pickup_nullable_gps_columns() -> None:
    """Không xóa nhầm dòng pickup bị khuyết accept_gps/pickup_gps (nullable_by_design theo Phase 1 §A5)."""
    lade_rules = load_yaml("dataengineer/configs/rules/lade_rules.yaml")
    df = pd.DataFrame(
        [
            {
                "order_id": "5001",
                "region_id": "9",
                "city": "Jilin",
                "courier_id": "393",
                "accept_time": "08-21 16:30:00",
                "time_window_start": None,
                "time_window_end": None,
                "lng": "126.96093",
                "lat": "44.41705",
                "aoi_id": "12",
                "aoi_type": "14",
                "pickup_time": "08-21 16:38:00",
                "pickup_gps_time": None,
                "pickup_gps_lng": None,
                "pickup_gps_lat": None,
                "accept_gps_time": None,
                "accept_gps_lng": None,
                "accept_gps_lat": None,
                "ds": "0821",
            }
        ]
    )

    res = clean_dataset_with_rules(df, rules_cfg=lade_rules, dataset_group="pickup")
    assert res.reconciled is True
    assert res.rows_cleaned == 1
    assert res.rows_rejected == 0


def test_cleaning_on_fixture_sample_csv() -> None:
    """Chạy Task 4 trên file fixture mẫu `lade_delivery_sample.csv`."""
    lade_rules = load_yaml("dataengineer/configs/rules/lade_rules.yaml")
    fixture_path: Path = resolve_repo_path("dataengineer/tests/fixtures/lade_delivery_sample.csv")
    df = pd.read_csv(fixture_path, dtype=str)

    res = clean_dataset_with_rules(df, rules_cfg=lade_rules, dataset_group="delivery")
    assert res.reconciled is True
    assert res.rows_cleaned == len(df)
    assert (res.cleaned_df["city"] == res.cleaned_df["city"].str.strip()).all()
