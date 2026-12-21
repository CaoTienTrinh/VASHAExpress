"""Task 5.1 & 5.4 (Column & Schema Mapping) — Ánh xạ tên cột, chuẩn hóa `city_std` (K5) và căn chỉnh schema đích."""

from __future__ import annotations

from typing import Any

import pandas as pd

from dataengineer.common.config_loader import resolve_city_std
from dataengineer.processing.transformation.convert import cast_columns_to_schema


def map_city_series(
    raw_city: pd.Series,
    contract: dict[str, Any],
    *,
    fallback_filename: str | None = None,
) -> pd.Series:
    """Ánh xạ chuỗi tên thành phố (tiếng Anh / tiếng Trung / mã code) sang `city_std` theo `city_registry` (K5)."""
    # Cache theo giá trị duy nhất để tối ưu tốc độ trên hàng triệu dòng
    unique_vals = raw_city.dropna().unique()
    lookup = {
        val: resolve_city_std(str(val), contract, fallback_filename=fallback_filename)
        for val in unique_vals
    }
    mapped = raw_city.map(lookup)

    # Nếu giá trị dòng bị thiếu nhưng tên file có mã thành phố (vd delivery_cq.csv) thì điền fallback
    if fallback_filename:
        fallback_city = resolve_city_std(None, contract, fallback_filename=fallback_filename)
        if fallback_city:
            mapped = mapped.fillna(fallback_city)

    return mapped.astype("string")


def rename_source_columns(df: pd.DataFrame, rename_map: dict[str, str]) -> pd.DataFrame:
    """Đổi tên các cột nguồn sang tên cột chuẩn đích (chỉ áp dụng với cột thực sự có mặt)."""
    active_map = {src: dst for src, dst in rename_map.items() if src in df.columns}
    return df.rename(columns=active_map)


def align_to_target_schema(
    df: pd.DataFrame,
    schema_cfg: dict[str, Any] | None,
) -> pd.DataFrame:
    """Sắp xếp đúng danh sách & thứ tự cột theo `target_columns` trong `configs/schemas/*.yaml` rồi ép kiểu (AC-06)."""
    if not schema_cfg:
        return df.copy()

    target_columns = schema_cfg.get("target_columns") or {}
    if not target_columns:
        return df.copy()

    out = df.copy()
    ordered_cols = [c for c in target_columns.keys() if c in out.columns]
    out = out[ordered_cols].copy()
    return cast_columns_to_schema(out, target_columns)
