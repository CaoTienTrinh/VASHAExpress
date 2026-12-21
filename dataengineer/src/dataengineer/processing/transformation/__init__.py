"""Task 5 — Pipeline Data Transformation tổng hợp, căn chỉnh cột & kiểu dữ liệu khớp `configs/schemas/` (AC-06)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from dataengineer.common.config_loader import load_yaml
from dataengineer.processing.transformation.convert import (
    cast_columns_to_schema,
    epsg3857_to_wgs84,
    haversine_km,
    parse_wkt_linestring_3857,
    wgs84_to_epsg3857,
)
from dataengineer.processing.transformation.identifiers import make_deterministic_id
from dataengineer.processing.transformation.mapping import (
    align_to_target_schema,
    map_city_series,
    rename_source_columns,
)
from dataengineer.processing.transformation.standardize import (
    impute_courier_timeline_gps,
    parse_lade_timestamps,
    transform_delivery_or_pickup,
    transform_openstreetmap,
    transform_road_network,
    transform_trajectory,
    transform_weather,
)

# Bản đồ tự động tra file schema đích theo loại bảng
_DEFAULT_SCHEMA_PATHS: dict[str, str] = {
    "delivery": "dataengineer/configs/schemas/lade_delivery.yaml",
    "pickup": "dataengineer/configs/schemas/lade_pickup.yaml",
    "road_network": "dataengineer/configs/schemas/lade_road_network.yaml",
    "trajectory": "dataengineer/configs/schemas/lade_trajectory.yaml",
    "openstreetmap": "dataengineer/configs/schemas/openstreetmap.yaml",
    "geographic_data": "dataengineer/configs/schemas/openstreetmap.yaml",
    "weather": "dataengineer/configs/schemas/weather.yaml",
    "weather_data": "dataengineer/configs/schemas/weather.yaml",
}


@dataclass
class TransformationResult:
    """Kết quả chuẩn hóa của Task 5 kèm kiểm tra đối soát: `rows_input == rows_transformed + rows_rejected`."""

    transformed_df: pd.DataFrame
    rejected_df: pd.DataFrame
    rows_input: int
    rows_transformed: int
    rows_rejected: int
    reconciled: bool


def transform_dataset(
    df: pd.DataFrame,
    *,
    dataset_type: str,
    contract: dict[str, Any],
    batch_id: str,
    source_file: str = "",
    schema_cfg: dict[str, Any] | None = None,
) -> TransformationResult:
    """Biến đổi Cleaned Dataset sang cấu trúc bảng đích khớp chính xác `configs/schemas/*.yaml`."""
    rows_input = len(df)
    dtype_key = dataset_type.strip().lower()

    if dtype_key in ("delivery", "pickup"):
        trf_df, rej_df = transform_delivery_or_pickup(
            df,
            task_type=dtype_key,
            contract=contract,
            batch_id=batch_id,
            source_file=source_file,
        )
    elif dtype_key == "road_network":
        trf_df, rej_df = transform_road_network(
            df,
            contract=contract,
            batch_id=batch_id,
            source_file=source_file,
        )
    elif dtype_key == "trajectory":
        trf_df, rej_df = transform_trajectory(
            df,
            contract=contract,
            batch_id=batch_id,
            source_file=source_file,
        )
    elif dtype_key in ("openstreetmap", "geographic_data"):
        trf_df, rej_df = transform_openstreetmap(
            df,
            contract=contract,
            batch_id=batch_id,
            source_name="openstreetmap",
        )
    elif dtype_key in ("weather", "weather_data"):
        trf_df, rej_df = transform_weather(
            df,
            contract=contract,
            batch_id=batch_id,
            source_name="weather",
        )
    else:
        raise ValueError(f"Không hỗ trợ dataset_type '{dataset_type}' trong Task 5 Transformation.")

    # Căn chỉnh thứ tự cột và ép kiểu chính xác theo schema YAML đích (AC-06)
    resolved_schema = schema_cfg
    if resolved_schema is None and dtype_key in _DEFAULT_SCHEMA_PATHS:
        resolved_schema = load_yaml(_DEFAULT_SCHEMA_PATHS[dtype_key])

    if not trf_df.empty and resolved_schema is not None:
        trf_df = align_to_target_schema(trf_df, resolved_schema).reset_index(drop=True)

    rows_transformed = len(trf_df)
    rows_rejected = len(rej_df)
    reconciled = rows_input == (rows_transformed + rows_rejected)

    return TransformationResult(
        transformed_df=trf_df,
        rejected_df=rej_df.reset_index(drop=True) if not rej_df.empty else pd.DataFrame(),
        rows_input=rows_input,
        rows_transformed=rows_transformed,
        rows_rejected=rows_rejected,
        reconciled=reconciled,
    )


__all__ = [
    "TransformationResult",
    "align_to_target_schema",
    "cast_columns_to_schema",
    "epsg3857_to_wgs84",
    "haversine_km",
    "impute_courier_timeline_gps",
    "make_deterministic_id",
    "map_city_series",
    "parse_lade_timestamps",
    "parse_wkt_linestring_3857",
    "rename_source_columns",
    "transform_dataset",
    "wgs84_to_epsg3857",
]
