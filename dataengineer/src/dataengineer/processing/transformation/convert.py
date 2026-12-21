"""Task 5.2 (Data Type Conversion) — Quy đổi CRS (`EPSG:3857 <-> WGS84`), Haversine, WKT và ép kiểu theo schema."""

from __future__ import annotations

import math
import re
from typing import Any

import numpy as np
import pandas as pd

EARTH_RADIUS_M = 6378137.0  # Bán kính Trái Đất chuẩn Web Mercator (EPSG:3857)
EARTH_MEAN_KM = 6371.0      # Bán kính trung bình Trái Đất (km) cho công thức Haversine
_WKT_PAIR_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)")


def epsg3857_to_wgs84(
    x_m: float | np.ndarray,
    y_m: float | np.ndarray,
) -> tuple[Any, Any]:
    """Chuyển đổi tọa độ mét phẳng Web Mercator (`EPSG:3857`) sang kinh độ/vĩ độ `WGS84` (`EPSG:4326`)."""
    x_arr = np.asarray(x_m, dtype=float)
    y_arr = np.asarray(y_m, dtype=float)
    lng = np.degrees(x_arr / EARTH_RADIUS_M)
    lat = np.degrees(2.0 * np.arctan(np.exp(y_arr / EARTH_RADIUS_M)) - (math.pi / 2.0))
    return lng, lat


def wgs84_to_epsg3857(
    lng_deg: float | np.ndarray,
    lat_deg: float | np.ndarray,
) -> tuple[Any, Any]:
    """Chuyển đổi tọa độ `WGS84` (`EPSG:4326`) sang mét phẳng `EPSG:3857` (để chiếu lên `roads.csv`)."""
    lng_arr = np.asarray(lng_deg, dtype=float)
    lat_clamped = np.clip(np.asarray(lat_deg, dtype=float), -85.05112878, 85.05112878)
    x_m = EARTH_RADIUS_M * np.radians(lng_arr)
    y_m = EARTH_RADIUS_M * np.log(np.tan((math.pi / 4.0) + (np.radians(lat_clamped) / 2.0)))
    return x_m, y_m


def haversine_km(
    lng1: pd.Series | np.ndarray,
    lat1: pd.Series | np.ndarray,
    lng2: pd.Series | np.ndarray,
    lat2: pd.Series | np.ndarray,
) -> np.ndarray:
    """Tính khoảng cách đường chim bay (km) giữa hai tập điểm tọa độ WGS84."""
    lon1_r = np.radians(np.asarray(lng1, dtype=float))
    lat1_r = np.radians(np.asarray(lat1, dtype=float))
    lon2_r = np.radians(np.asarray(lng2, dtype=float))
    lat2_r = np.radians(np.asarray(lat2, dtype=float))

    dlon = lon2_r - lon1_r
    dlat = lat2_r - lat1_r
    a = np.sin(dlat / 2.0) ** 2 + np.cos(lat1_r) * np.cos(lat2_r) * (np.sin(dlon / 2.0) ** 2)
    return EARTH_MEAN_KM * 2.0 * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


def parse_wkt_linestring_3857(
    wkt_text: Any,
) -> tuple[float, float, float, float, float] | None:
    """Parse chuỗi WKT `LINESTRING` hệ `EPSG:3857` -> `(length_m, start_lng, start_lat, end_lng, end_lat)`."""
    if not isinstance(wkt_text, str):
        return None
    matches = _WKT_PAIR_RE.findall(wkt_text)
    if len(matches) < 2:
        return None

    pts = [(float(x), float(y)) for x, y in matches]
    length_m = sum(
        math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
        for i in range(len(pts) - 1)
    )
    start_lng, start_lat = epsg3857_to_wgs84(pts[0][0], pts[0][1])
    end_lng, end_lat = epsg3857_to_wgs84(pts[-1][0], pts[-1][1])
    return (
        round(float(length_m), 2),
        float(start_lng),
        float(start_lat),
        float(end_lng),
        float(end_lat),
    )


def cast_columns_to_schema(
    df: pd.DataFrame,
    target_columns: dict[str, dict[str, Any]],
) -> pd.DataFrame:
    """Ép kiểu từng cột trong DataFrame khớp với `dtype` khai báo trong `configs/schemas/*.yaml` (AC-06)."""
    if df.empty:
        return df.copy()

    out = df.copy()
    for col, spec in target_columns.items():
        if col not in out.columns:
            continue
        dtype = str(spec.get("dtype", "")).lower()
        nullable = bool(spec.get("nullable", True))

        if dtype == "string":
            out[col] = out[col].astype("string")
        elif dtype == "float64":
            out[col] = pd.to_numeric(out[col], errors="coerce").astype("float64")
        elif dtype == "int64":
            numeric = pd.to_numeric(out[col], errors="coerce")
            # Dùng kiểu Int64 (nullable) nếu cột cho phép null, ngược lại ép int64 chuẩn
            out[col] = numeric.astype("Int64") if (nullable or numeric.isna().any()) else numeric.astype("int64")
        elif dtype == "bool":
            out[col] = out[col].astype("bool")
        elif dtype == "timestamp":
            out[col] = pd.to_datetime(out[col], errors="coerce")

    return out
