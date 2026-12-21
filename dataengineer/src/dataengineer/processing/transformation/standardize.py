"""Task 5.3 & 5.6 (Format Standardization & Target Dataset) — Chuẩn hóa thời gian, GPS timeline, đường bộ và nguồn ngoài."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from dataengineer.processing.transformation.convert import (
    haversine_km,
    parse_wkt_linestring_3857,
)
from dataengineer.processing.transformation.mapping import (
    map_city_series,
    rename_source_columns,
)


def parse_lade_timestamps(raw_series: pd.Series, ref_year: int = 2022) -> pd.Series:
    """Parse chuỗi thời gian LaDe (`MM-DD HH:MM:SS`) bằng cách gắn năm tham chiếu `ref_year=2022` (Phase 1 §C1)."""
    s = raw_series.astype("string").str.strip()
    has_year = s.str.match(r"^\d{4}-\d{2}-\d{2}").fillna(False)
    prefixed = s.where(has_year, f"{ref_year}-" + s)
    return pd.to_datetime(prefixed, format="%Y-%m-%d %H:%M:%S", errors="coerce")


def _normalize_mmdd(raw_series: pd.Series) -> pd.Series:
    """Chuẩn hóa cột ngày `ds` về chuỗi 4 ký tự `MMDD` (vd `'501'` -> `'0501'`, `'0925'` -> `'0925'`)."""
    s = raw_series.astype("string").str.strip()
    return s.str.zfill(4)


def impute_courier_timeline_gps(
    df: pd.DataFrame,
    *,
    max_gap_sec: float = 1800.0,
) -> pd.DataFrame:
    """Nội suy tọa độ `accept_gps` bị khuyết bằng ping gần nhất (<= 30 phút) của cùng shipper trong ngày `ds`.

    Các trạng thái `gps_status`:
    - `RAW_GPS`: Có sẵn tọa độ GPS gốc.
    - `IMPUTED_TIMELINE_30M`: Nội suy được từ ping khác của cùng `(courier_id, ds)` trong vòng 30 phút.
    - `MISSING_BY_DESIGN`: Không có ping lân cận, giữ nguyên `NaN` (không xóa dòng).
    """
    out = df.copy()
    has_raw = out["accept_gps_lng"].notna() & out["accept_gps_lat"].notna()
    out["gps_status"] = np.where(has_raw, "RAW_GPS", "MISSING_BY_DESIGN")

    missing_idx = out.index[~has_raw]
    if len(missing_idx) == 0:
        return out

    # Tập hợp các mốc ping đã biết vị trí của từng shipper trong ngày (từ accept_gps hợp lệ & finish_gps/đích)
    pings_accept = out.loc[has_raw, ["courier_id", "ds", "accept_ts", "accept_gps_lng", "accept_gps_lat"]].rename(
        columns={"accept_ts": "ping_ts", "accept_gps_lng": "p_lng", "accept_gps_lat": "p_lat"}
    )
    pings_finish = pd.DataFrame(
        {
            "courier_id": out["courier_id"],
            "ds": out["ds"],
            "ping_ts": out["finish_ts"],
            "p_lng": out["finish_gps_lng"].fillna(out["lng"]),
            "p_lat": out["finish_gps_lat"].fillna(out["lat"]),
        }
    ).dropna(subset=["ping_ts", "p_lng", "p_lat"])

    pings = (
        pd.concat([pings_accept, pings_finish], ignore_index=True)
        .dropna(subset=["ping_ts"])
        .sort_values("ping_ts")
    )
    if pings.empty:
        return out

    targets = (
        out.loc[missing_idx, ["courier_id", "ds", "accept_ts"]]
        .dropna(subset=["accept_ts"])
        .reset_index()
        .sort_values("accept_ts")
    )
    if targets.empty:
        return out

    merged = pd.merge_asof(
        targets,
        pings,
        left_on="accept_ts",
        right_on="ping_ts",
        by=["courier_id", "ds"],
        direction="nearest",
        tolerance=pd.Timedelta(seconds=max_gap_sec),
    )
    found = merged.dropna(subset=["p_lng", "p_lat"])
    if not found.empty:
        row_ids = found["index"].to_numpy()
        out.loc[row_ids, "accept_gps_lng"] = found["p_lng"].to_numpy()
        out.loc[row_ids, "accept_gps_lat"] = found["p_lat"].to_numpy()
        out.loc[row_ids, "gps_status"] = "IMPUTED_TIMELINE_30M"

    return out


def _split_rejected(
    df: pd.DataFrame,
    bad_mask: pd.Series,
    reason_series: pd.Series,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Tách các dòng chuyển đổi thất bại sang `rejected_df` kèm `_rule_violated` & `_reject_reason`."""
    if not bad_mask.any():
        return df.copy(), pd.DataFrame()

    rejected = df.loc[bad_mask].copy()
    rejected["_rule_violated"] = "TRANSFORMATION_FAILED"
    rejected["_reject_reason"] = reason_series.loc[bad_mask]
    return df.loc[~bad_mask].copy(), rejected


def transform_delivery_or_pickup(
    df: pd.DataFrame,
    *,
    task_type: str,
    contract: dict[str, Any],
    batch_id: str,
    source_file: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Biến đổi bảng `delivery` hoặc `pickup` của LaDe về đúng schema đích (`lade_delivery.yaml` / `lade_pickup.yaml`)."""
    if df.empty:
        return df.copy(), pd.DataFrame()

    ref_year = int((contract.get("execution_governance") or {}).get("ref_year", 2022))
    finish_col = "delivery_time" if task_type == "delivery" else "pickup_time"
    finish_gps_lng_col = "delivery_gps_lng" if task_type == "delivery" else "pickup_gps_lng"
    finish_gps_lat_col = "delivery_gps_lat" if task_type == "delivery" else "pickup_gps_lat"

    out = df.copy()
    out["city_std"] = map_city_series(out["city"], contract, fallback_filename=source_file)
    out["order_id"] = out["order_id"].astype("string")
    out["ds"] = _normalize_mmdd(out["ds"])

    # Giữ song song chuỗi thời gian gốc và cột timestamp đã gắn năm tham chiếu 2022
    out["accept_time_raw"] = out["accept_time"].astype("string")
    out["finish_time_raw"] = out[finish_col].astype("string")
    out["accept_ts"] = parse_lade_timestamps(out["accept_time_raw"], ref_year=ref_year)
    out["finish_ts"] = parse_lade_timestamps(out["finish_time_raw"], ref_year=ref_year)

    # Chuẩn hóa tên cột GPS hoàn tất dùng chung giữa delivery và pickup
    out["finish_gps_lng"] = pd.to_numeric(out.get(finish_gps_lng_col), errors="coerce")
    out["finish_gps_lat"] = pd.to_numeric(out.get(finish_gps_lat_col), errors="coerce")
    out["accept_gps_lng"] = pd.to_numeric(out.get("accept_gps_lng"), errors="coerce")
    out["accept_gps_lat"] = pd.to_numeric(out.get("accept_gps_lat"), errors="coerce")

    # Tách dòng lỗi chuyển đổi (không ánh xạ được thành phố hoặc timestamp hỏng thành NaT)
    bad_city = out["city_std"].isna()
    bad_ts = out["accept_ts"].isna() | out["finish_ts"].isna()
    reasons = pd.Series("", index=out.index, dtype="object")
    reasons = reasons.where(~bad_city, "Không ánh xạ được city_std")
    reasons = reasons.where(~bad_ts, "Không parse được accept_ts hoặc finish_ts")

    valid_df, rejected_df = _split_rejected(out, bad_city | bad_ts, reasons)
    if valid_df.empty:
        return valid_df, rejected_df

    # Nội suy GPS bị thiếu theo dòng thời gian shipper (<= 30 phút) và tính khoảng cách / thời lượng
    valid_df = impute_courier_timeline_gps(valid_df)
    valid_df["duration_minutes"] = (
        (valid_df["finish_ts"] - valid_df["accept_ts"]).dt.total_seconds() / 60.0
    ).round(2)
    valid_df["is_overnight_rollover"] = valid_df["finish_ts"].dt.date > valid_df["accept_ts"].dt.date

    has_gps_for_dist = valid_df["accept_gps_lng"].notna() & valid_df["accept_gps_lat"].notna()
    valid_df["distance_km"] = np.nan
    if has_gps_for_dist.any():
        valid_df.loc[has_gps_for_dist, "distance_km"] = np.round(
            haversine_km(
                valid_df.loc[has_gps_for_dist, "accept_gps_lng"],
                valid_df.loc[has_gps_for_dist, "accept_gps_lat"],
                valid_df.loc[has_gps_for_dist, "lng"],
                valid_df.loc[has_gps_for_dist, "lat"],
            ),
            4,
        )

    # Bổ sung 6 cột SLA khung giờ hẹn riêng cho chiều lấy hàng (pickup)
    if task_type == "pickup":
        valid_df["time_window_start_raw"] = valid_df.get("time_window_start", pd.Series(pd.NA, index=valid_df.index)).astype("string")
        valid_df["time_window_end_raw"] = valid_df.get("time_window_end", pd.Series(pd.NA, index=valid_df.index)).astype("string")
        valid_df["time_window_start_ts"] = parse_lade_timestamps(valid_df["time_window_start_raw"], ref_year=ref_year)
        valid_df["time_window_end_ts"] = parse_lade_timestamps(valid_df["time_window_end_raw"], ref_year=ref_year)
        valid_df["sla_buffer_minutes"] = (
            (valid_df["time_window_end_ts"] - valid_df["finish_ts"]).dt.total_seconds() / 60.0
        ).round(2)
        valid_df["is_sla_breached"] = (
            valid_df["time_window_end_ts"].notna()
            & (valid_df["finish_ts"] > valid_df["time_window_end_ts"])
        )

    valid_df["batch_id"] = batch_id
    valid_df["source_file"] = source_file
    return valid_df, rejected_df


def transform_road_network(
    df: pd.DataFrame,
    *,
    contract: dict[str, Any],
    batch_id: str,
    source_file: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Biến đổi `roads.csv` (`EPSG:3857`) -> tính `length_m`, ước lượng tốc độ theo `fclass` và quy đổi đầu/cuối sang WGS84."""
    if df.empty:
        return df.copy(), pd.DataFrame()

    out = df.copy()
    out["city_std"] = map_city_series(out["city"], contract)
    out["has_name"] = out["name"].notna() if "name" in out.columns else False
    out["has_ref"] = out["ref"].notna() if "ref" in out.columns else False
    out["geometry_wkt_3857"] = out["geometry"].astype("string")

    # Parse hình học LINESTRING (EPSG:3857) lấy chiều dài mét & tọa độ đầu/cuối WGS84
    parsed_geom = out["geometry_wkt_3857"].map(parse_wkt_linestring_3857)
    bad_geom = parsed_geom.isna()
    bad_city = out["city_std"].isna()
    reasons = pd.Series("", index=out.index, dtype="object")
    reasons = reasons.where(~bad_city, "Không ánh xạ được city_std cho đoạn đường")
    reasons = reasons.where(~bad_geom, "Chuỗi WKT LINESTRING không hợp lệ")

    valid_df, rejected_df = _split_rejected(out, bad_city | bad_geom, reasons)
    if valid_df.empty:
        return valid_df, rejected_df

    geom_tuples = parsed_geom.loc[valid_df.index].tolist()
    geom_cols = pd.DataFrame(
        geom_tuples,
        index=valid_df.index,
        columns=["length_m", "start_lng_wgs84", "start_lat_wgs84", "end_lng_wgs84", "end_lat_wgs84"],
    )
    for col in geom_cols.columns:
        valid_df[col] = geom_cols[col]

    # Ước lượng tốc độ theo cấp đường fclass (vì cột maxspeed gốc khuyết ~98.7%)
    speed_map = contract.get("road_fclass_speeds_kmh") or {"default": 25.0}
    default_speed = float(speed_map.get("default", 25.0))
    valid_df["assumed_speed_kmh"] = (
        valid_df["fclass"].astype("string").str.lower().map(lambda f: float(speed_map.get(str(f), default_speed)))
    )
    valid_df["travel_time_sec"] = np.round(
        (valid_df["length_m"] / 1000.0) / (valid_df["assumed_speed_kmh"] / 3600.0),
        2,
    )
    valid_df["batch_id"] = batch_id
    valid_df["source_file"] = source_file
    return valid_df, rejected_df


def transform_trajectory(
    df: pd.DataFrame,
    *,
    contract: dict[str, Any],
    batch_id: str,
    source_file: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Biến đổi `courier_detailed_trajectory_20s` (giữ nguyên hệ mét cục bộ ẩn danh `x_local_m`, `y_local_m`)."""
    if df.empty:
        return df.copy(), pd.DataFrame()

    ref_year = int((contract.get("execution_governance") or {}).get("ref_year", 2022))
    out = df.copy()
    out["postman_id"] = out["postman_id"].astype("string")
    out["ds"] = out["ds"].astype("string").str.strip()
    out["gps_time_raw"] = out["gps_time"].astype("string")
    out["gps_ts"] = parse_lade_timestamps(out["gps_time_raw"], ref_year=ref_year)
    out["x_local_m"] = pd.to_numeric(out["lng"], errors="coerce")
    out["y_local_m"] = pd.to_numeric(out["lat"], errors="coerce")

    bad_mask = out["gps_ts"].isna() | out["x_local_m"].isna() | out["y_local_m"].isna()
    reasons = pd.Series("Lỗi parse gps_ts hoặc tọa độ cục bộ", index=out.index, dtype="object")
    valid_df, rejected_df = _split_rejected(out, bad_mask, reasons)
    if valid_df.empty:
        return valid_df, rejected_df

    valid_df["batch_id"] = batch_id
    valid_df["source_file"] = source_file
    return valid_df, rejected_df


def transform_openstreetmap(
    df: pd.DataFrame,
    *,
    contract: dict[str, Any],
    batch_id: str,
    source_name: str = "openstreetmap",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Biến đổi dữ liệu POI OpenStreetMap về schema `source_external.geographic_data` (`openstreetmap.yaml`)."""
    if df.empty:
        return df.copy(), pd.DataFrame()

    out = rename_source_columns(df, {"latitude": "lat", "longitude": "lng"}).copy()
    out["city_std"] = map_city_series(out["city_std"], contract)

    if "place_name" not in out.columns:
        out["place_name"] = pd.NA
    if "subcategory" not in out.columns:
        out["subcategory"] = pd.NA

    bad_mask = out["city_std"].isna() | out["lat"].isna() | out["lng"].isna()
    reasons = pd.Series("Thiếu city_std hoặc tọa độ lat/lng hợp lệ", index=out.index, dtype="object")
    valid_df, rejected_df = _split_rejected(out, bad_mask, reasons)
    if valid_df.empty:
        return valid_df, rejected_df

    valid_df["batch_id"] = batch_id
    valid_df["source_name"] = source_name
    return valid_df, rejected_df


def transform_weather(
    df: pd.DataFrame,
    *,
    contract: dict[str, Any],
    batch_id: str,
    source_name: str = "weather",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Biến đổi dữ liệu thời tiết Open-Meteo về schema `source_external.weather_data` (`weather.yaml`)."""
    if df.empty:
        return df.copy(), pd.DataFrame()

    out = df.copy()
    out["city_std"] = map_city_series(out["city_std"], contract)
    out["obs_time"] = pd.to_datetime(out["obs_time"], errors="coerce")

    bad_mask = out["city_std"].isna() | out["obs_time"].isna()
    reasons = pd.Series("Không ánh xạ được city_std hoặc lỗi parse obs_time", index=out.index, dtype="object")
    valid_df, rejected_df = _split_rejected(out, bad_mask, reasons)
    if valid_df.empty:
        return valid_df, rejected_df

    valid_df["ds"] = valid_df["obs_time"].dt.strftime("%m%d").astype("string")
    valid_df["obs_hour"] = valid_df["obs_time"].dt.hour.astype("int64")
    valid_df["is_rainy"] = pd.to_numeric(valid_df["precipitation_mm"], errors="coerce").fillna(0.0) > 0.0
    valid_df["batch_id"] = batch_id
    valid_df["source_name"] = source_name
    return valid_df, rejected_df
