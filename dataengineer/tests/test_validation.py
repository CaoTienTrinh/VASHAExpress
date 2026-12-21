"""Kiểm thử tự động cho Task 5 (Transformation — AC-06) và Task 6 (Validation 2 mức — AC-07)."""

from __future__ import annotations

import pandas as pd

from dataengineer.common.config_loader import load_contract, load_yaml, resolve_repo_path
from dataengineer.processing.cleaning import clean_dataset_with_rules
from dataengineer.processing.transformation import make_deterministic_id, transform_dataset
from dataengineer.processing.validation import validate_dataset


def test_transformation_matches_target_schemas_ac06() -> None:
    """Kiểm chứng AC-06: tên cột và thứ tự cột sau Transformation khớp chính xác `configs/schemas/*.yaml`."""
    contract = load_contract()
    lade_rules = load_yaml("dataengineer/configs/rules/lade_rules.yaml")

    # 1. Delivery từ fixture mẫu
    df_raw = pd.read_csv(resolve_repo_path("dataengineer/tests/fixtures/lade_delivery_sample.csv"), dtype=str)
    cleaned = clean_dataset_with_rules(df_raw, rules_cfg=lade_rules, dataset_group="delivery").cleaned_df
    trf_deliv = transform_dataset(cleaned, dataset_type="delivery", contract=contract, batch_id="b_d", source_file="sample.csv")
    deliv_schema = load_yaml("dataengineer/configs/schemas/lade_delivery.yaml")

    assert trf_deliv.reconciled is True
    assert list(trf_deliv.transformed_df.columns) == list(deliv_schema["target_columns"].keys())
    # Dòng 100003 vắt qua đêm (23:10 -> 07:45 hôm sau) phải được đánh dấu overnight rollover
    rollover_row = trf_deliv.transformed_df.loc[trf_deliv.transformed_df["order_id"] == "100003"].iloc[0]
    assert bool(rollover_row["is_overnight_rollover"]) is True

    # 2. OpenStreetMap & Open-Meteo Weather giữ nguyên schema riêng
    df_osm = pd.DataFrame(
        [{"osm_type": "node", "osm_id": 101, "city_std": "Yantai", "latitude": 37.5, "longitude": 121.4, "category": "amenity"}]
    )
    trf_osm = transform_dataset(df_osm, dataset_type="geographic_data", contract=contract, batch_id="b_osm")
    assert list(trf_osm.transformed_df.columns) == list(load_yaml("dataengineer/configs/schemas/openstreetmap.yaml")["target_columns"].keys())

    df_w = pd.DataFrame(
        [{"city_std": "Yantai", "obs_time": "2022-06-01T14:00", "temperature_c": 23.0, "humidity_pct": 60.0, "precipitation_mm": 2.5, "wind_speed_kmh": 10.0}]
    )
    trf_w = transform_dataset(df_w, dataset_type="weather_data", contract=contract, batch_id="b_w")
    assert list(trf_w.transformed_df.columns) == list(load_yaml("dataengineer/configs/schemas/weather.yaml")["target_columns"].keys())
    assert bool(trf_w.transformed_df.iloc[0]["is_rainy"]) is True

    # 3. Định danh ổn định (deterministic) chạy lại cho cùng kết quả
    assert make_deterministic_id("rec", "a", "b") == make_deterministic_id("rec", "a", "b")


def test_validation_accepts_overnight_rollover_and_blocks_high_error_batch_ac07() -> None:
    """Kiểm chứng AC-07: cho phép đơn vắt qua đêm, tách bản ghi sai và chặn batch khi tỷ lệ lỗi > 5%."""
    contract = load_contract()
    lade_rules = load_yaml("dataengineer/configs/rules/lade_rules.yaml")
    deliv_schema = load_yaml("dataengineer/configs/schemas/lade_delivery.yaml")

    rows = [
        # Hợp lệ (vắt qua đêm)
        {
            "order_id": "1", "region_id": "1", "city": "Jilin", "courier_id": "10",
            "lng": "126.55", "lat": "43.84", "aoi_id": "5", "aoi_type": "1",
            "accept_time": "06-01 23:00:00", "delivery_time": "06-02 08:00:00", "ds": "0601",
            "accept_gps_lng": "126.55", "accept_gps_lat": "43.84",
            "delivery_gps_lng": "126.55", "delivery_gps_lat": "43.84",
        },
        # Sai quy tắc nghiệp vụ: delivery_time < accept_time
        {
            "order_id": "2", "region_id": "1", "city": "Jilin", "courier_id": "10",
            "lng": "126.55", "lat": "43.84", "aoi_id": "5", "aoi_type": "1",
            "accept_time": "06-01 10:00:00", "delivery_time": "06-01 09:00:00", "ds": "0601",
            "accept_gps_lng": "126.55", "accept_gps_lat": "43.84",
            "delivery_gps_lng": "126.55", "delivery_gps_lat": "43.84",
        },
        # Sai bbox: tọa độ Chongqing nhưng gắn nhãn Jilin
        {
            "order_id": "3", "region_id": "1", "city": "Jilin", "courier_id": "10",
            "lng": "106.55", "lat": "29.56", "aoi_id": "5", "aoi_type": "1",
            "accept_time": "06-01 08:00:00", "delivery_time": "06-01 09:00:00", "ds": "0601",
            "accept_gps_lng": "126.55", "accept_gps_lat": "43.84",
            "delivery_gps_lng": "126.55", "delivery_gps_lat": "43.84",
        },
    ]
    trf = transform_dataset(pd.DataFrame(rows), dataset_type="delivery", contract=contract, batch_id="b_val", source_file="v.csv")
    # Thêm 1 bản trùng khóa chính để kiểm tra unique_check
    df_in = pd.concat([trf.transformed_df, trf.transformed_df.iloc[[0]]], ignore_index=True)

    val = validate_dataset(df_in, dataset_type="delivery", schema_cfg=deliv_schema, rules_cfg=lade_rules, contract=contract)
    assert val.reconciled is True
    assert val.rows_valid == 1
    assert val.rows_invalid == 3
    assert val.batch_passed is False
    assert set(val.invalid_df["_rule_violated"]) == {
        "VALIDATION_DUPLICATE_PK",
        "DURATION_OUT_OF_BOUNDS",
        "OUTSIDE_CITY_BOUNDING_BOX",
    }


def test_validation_blocks_missing_schema_column() -> None:
    """Thiếu cột bắt buộc trong schema phải đánh dấu `batch_passed = False` ngay ở Lớp 1."""
    contract = load_contract()
    lade_rules = load_yaml("dataengineer/configs/rules/lade_rules.yaml")
    deliv_schema = load_yaml("dataengineer/configs/schemas/lade_delivery.yaml")

    df_bad = pd.DataFrame([{"city_std": "Jilin"}])
    val = validate_dataset(df_bad, dataset_type="delivery", schema_cfg=deliv_schema, rules_cfg=lade_rules, contract=contract)
    assert val.batch_passed is False
    assert val.rows_valid == 0
    assert any("Thiếu cột bắt buộc" in r for r in val.batch_fail_reasons)
