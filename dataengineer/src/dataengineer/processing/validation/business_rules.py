"""Task 6.6 (Business Rules — Gate C2) — Kiểm tra ngưỡng hợp lý về thời lượng, khung giờ hẹn, bbox và khí tượng."""

from __future__ import annotations

from typing import Any

import pandas as pd


def _check_city_bounding_boxes(df: pd.DataFrame, contract: dict[str, Any]) -> pd.Series:
    """Kiểm tra tọa độ (`lng`, `lat`) nằm trong khung bao Trung Quốc và `bbox` chi tiết của từng `city_std`."""
    coarse = (contract.get("crs_governance") or {}).get("china_coarse_bounds") or {}
    c_lng_min = float(coarse.get("lng_min", 70.0))
    c_lng_max = float(coarse.get("lng_max", 140.0))
    c_lat_min = float(coarse.get("lat_min", 15.0))
    c_lat_max = float(coarse.get("lat_max", 55.0))

    bad_coord = (
        (df["lng"] < c_lng_min)
        | (df["lng"] > c_lng_max)
        | (df["lat"] < c_lat_min)
        | (df["lat"] > c_lat_max)
    )

    city_reg = contract.get("city_registry") or {}
    for city_name, info in city_reg.items():
        bbox = info.get("bbox")
        if not bbox:
            continue
        in_city = df["city_std"] == city_name
        if in_city.any():
            out_box = in_city & (
                (df["lng"] < float(bbox["lng_min"]))
                | (df["lng"] > float(bbox["lng_max"]))
                | (df["lat"] < float(bbox["lat_min"]))
                | (df["lat"] > float(bbox["lat_max"]))
            )
            bad_coord = bad_coord | out_box

    return bad_coord


def check_business_rules(
    df: pd.DataFrame,
    *,
    dataset_type: str,
    rules_cfg: dict[str, Any],
    contract: dict[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Áp dụng quy tắc nghiệp vụ riêng theo từng nguồn (chỉ chấp nhận hoặc từ chối, không sửa giá trị)."""
    if df.empty:
        return df.copy(), pd.DataFrame(), {"invalid_rows": 0, "rule_breakdown": {}}

    dtype_key = dataset_type.strip().lower()
    val_rules = rules_cfg.get("validation") or {}

    bad_mask = pd.Series(False, index=df.index)
    rule_col = pd.Series("", index=df.index, dtype="object")
    reason_col = pd.Series("", index=df.index, dtype="object")

    def _flag(mask: pd.Series, rule_code: str, reason_msg: str) -> None:
        nonlocal bad_mask, rule_col, reason_col
        if mask.any():
            rule_col = rule_col.where(~mask, rule_code)
            reason_col = reason_col.where(~mask, reason_msg)
            bad_mask = bad_mask | mask

    if dtype_key in ("delivery", "pickup"):
        # Quy tắc 1: Thời lượng giao/nhận phải hợp lệ (>= 0 và <= 7 ngày để cho phép overnight rollover)
        dur_cfg = val_rules.get("positive_duration") or {}
        min_m = float(dur_cfg.get("min_minutes", 0.0))
        max_m = float(dur_cfg.get("max_minutes", 10080.0))
        _flag(
            (df["duration_minutes"] < min_m) | (df["duration_minutes"] > max_m),
            "DURATION_OUT_OF_BOUNDS",
            f"Thời lượng duration_minutes ngoài ngưỡng [{min_m}, {max_m}] phút",
        )

        # Quy tắc 2: Riêng pickup, khung giờ hẹn (nếu có đủ 2 mốc) bắt buộc start < end
        if dtype_key == "pickup" and {"time_window_start_ts", "time_window_end_ts"}.issubset(df.columns):
            has_tw = df["time_window_start_ts"].notna() & df["time_window_end_ts"].notna()
            _flag(
                has_tw & (df["time_window_start_ts"] >= df["time_window_end_ts"]),
                "INVALID_TIME_WINDOW",
                "Khung giờ hẹn không hợp lệ (time_window_start_ts >= time_window_end_ts)",
            )

        # Quy tắc 3: Tọa độ đích nằm trong bbox của thành phố tương ứng
        _flag(
            _check_city_bounding_boxes(df, contract),
            "OUTSIDE_CITY_BOUNDING_BOX",
            "Tọa độ (lng, lat) nằm ngoài khung bao địa lý của thành phố",
        )

    elif dtype_key == "road_network":
        _flag(
            (df["length_m"] <= 0.0) | (df["assumed_speed_kmh"] <= 0.0) | (df["travel_time_sec"] <= 0.0),
            "NON_POSITIVE_ROAD_METRICS",
            "Chiều dài, tốc độ ước lượng hoặc thời gian di chuyển đoạn đường <= 0",
        )

    elif dtype_key == "trajectory":
        # Nhánh quỹ đạo traj_20s nằm ở miền dương cục bộ (> 1000m theo Phase 1 §C1)
        t_cfg = val_rules.get("trajectory_bounds_and_speed") or {}
        min_c = float(t_cfg.get("min_local_coord", 1000.0))
        _flag(
            (df["x_local_m"] <= min_c) | (df["y_local_m"] <= min_c),
            "TRAJECTORY_COORD_NOISE",
            f"Tọa độ cục bộ (x_local_m, y_local_m) <= {min_c}",
        )

    elif dtype_key in ("openstreetmap", "geographic_data"):
        c_cfg = val_rules.get("coordinate_bounds") or {}
        bad_osm = (
            (df["lng"] < float(c_cfg.get("lng_min", 70.0)))
            | (df["lng"] > float(c_cfg.get("lng_max", 140.0)))
            | (df["lat"] < float(c_cfg.get("lat_min", 15.0)))
            | (df["lat"] > float(c_cfg.get("lat_max", 55.0)))
        )
        _flag(bad_osm, "OSM_COORD_OUT_OF_BOUNDS", "Tọa độ POI OpenStreetMap nằm ngoài phạm vi hợp lệ")

    elif dtype_key in ("weather", "weather_data"):
        w_cfg = val_rules.get("plausible_ranges") or {}
        bad_temp = (df["temperature_c"] < float(w_cfg.get("temperature_min_c", -50.0))) | (
            df["temperature_c"] > float(w_cfg.get("temperature_max_c", 55.0))
        )
        bad_precip = (df["precipitation_mm"] < float(w_cfg.get("precipitation_min_mm", 0.0))) | (
            df["precipitation_mm"] > float(w_cfg.get("precipitation_max_mm", 500.0))
        )
        bad_hum = df["humidity_pct"].notna() & (
            (df["humidity_pct"] < float(w_cfg.get("humidity_min_pct", 0.0)))
            | (df["humidity_pct"] > float(w_cfg.get("humidity_max_pct", 100.0)))
        )
        bad_wind = df["wind_speed_kmh"].notna() & (
            (df["wind_speed_kmh"] < float(w_cfg.get("wind_speed_min_kmh", 0.0)))
            | (df["wind_speed_kmh"] > float(w_cfg.get("wind_speed_max_kmh", 250.0)))
        )
        _flag(
            bad_temp | bad_precip | bad_hum | bad_wind,
            "WEATHER_OUT_OF_PLAUSIBLE_RANGE",
            "Chỉ số thời tiết (nhiệt độ/độ ẩm/mưa/gió) vượt ngưỡng hợp lý",
        )

    if not bad_mask.any():
        return df.copy(), pd.DataFrame(), {"invalid_rows": 0, "rule_breakdown": {}}

    invalid = df.loc[bad_mask].copy()
    invalid["_rule_violated"] = rule_col.loc[bad_mask]
    invalid["_reject_reason"] = reason_col.loc[bad_mask]

    rule_breakdown = {str(k): int(v) for k, v in invalid["_rule_violated"].value_counts().items()}
    valid = df.loc[~bad_mask].copy()
    return valid, invalid, {
        "invalid_rows": int(len(invalid)),
        "rule_breakdown": rule_breakdown,
    }
