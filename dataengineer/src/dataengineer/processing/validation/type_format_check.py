"""Task 6.3 & 6.5 (Type & Format Validation) — Kiểm tra kiểu dữ liệu, định dạng ngày `ds`, timestamp và `city_std`."""

from __future__ import annotations

from typing import Any

import pandas as pd


def _check_column_dtype(series: pd.Series, expected_dtype: str) -> bool:
    """Kiểm tra kiểu dữ liệu mức cột của Series có tương thích với `dtype` trong schema YAML không."""
    dt = expected_dtype.lower()
    if dt == "string":
        return bool(pd.api.types.is_string_dtype(series) or series.dtype == "object")
    if dt == "int64":
        return bool(pd.api.types.is_integer_dtype(series))
    if dt == "float64":
        return bool(pd.api.types.is_numeric_dtype(series))
    if dt == "bool":
        return bool(pd.api.types.is_bool_dtype(series))
    if dt == "timestamp":
        return bool(pd.api.types.is_datetime64_any_dtype(series))
    return True


def check_types_and_formats(
    df: pd.DataFrame,
    schema_cfg: dict[str, Any],
    contract: dict[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Kiểm tra tương thích kiểu dữ liệu mức cột và định dạng từng dòng (`ds`, `city_std`, `timestamp`)."""
    if df.empty:
        return df.copy(), pd.DataFrame(), {"dtype_mismatches": {}, "invalid_rows": 0}

    target_columns = schema_cfg.get("target_columns") or {}
    dtype_mismatches: dict[str, str] = {}

    for col, spec in target_columns.items():
        if col not in df.columns:
            continue
        expected = str(spec.get("dtype", ""))
        if expected and not _check_column_dtype(df[col], expected):
            dtype_mismatches[col] = f"expected={expected}, actual={df[col].dtype}"

    bad_mask = pd.Series(False, index=df.index)
    reason_series = pd.Series("", index=df.index, dtype="object")

    # Kiểm tra định dạng `city_std` thuộc danh sách 5 thành phố hợp lệ trong contract.yaml
    if "city_std" in df.columns:
        valid_cities = set((contract.get("city_registry") or {}).keys())
        if valid_cities:
            bad_city = df["city_std"].notna() & ~df["city_std"].astype(str).isin(valid_cities)
            reason_series = reason_series.where(~bad_city, "Giá trị city_std không thuộc city_registry")
            bad_mask = bad_mask | bad_city

    # Kiểm tra định dạng `ds` (chuỗi 3–4 chữ số hợp lệ)
    if "ds" in df.columns:
        bad_ds = df["ds"].notna() & ~df["ds"].astype(str).str.match(r"^\d{3,4}$")
        reason_series = reason_series.where(~bad_ds, "Định dạng ngày vận hành ds không hợp lệ")
        bad_mask = bad_mask | bad_ds

    # Kiểm tra các cột timestamp không nullable không bị NaT
    for col, spec in target_columns.items():
        if col in df.columns and str(spec.get("dtype", "")).lower() == "timestamp" and not bool(spec.get("nullable", True)):
            bad_ts = df[col].isna()
            reason_series = reason_series.where(~bad_ts, f"Cột thời gian {col} bị NaT")
            bad_mask = bad_mask | bad_ts

    if not bad_mask.any():
        return df.copy(), pd.DataFrame(), {
            "dtype_mismatches": dtype_mismatches,
            "invalid_rows": 0,
        }

    invalid = df.loc[bad_mask].copy()
    invalid["_rule_violated"] = "VALIDATION_TYPE_FORMAT"
    invalid["_reject_reason"] = reason_series.loc[bad_mask]

    valid = df.loc[~bad_mask].copy()
    return valid, invalid, {
        "dtype_mismatches": dtype_mismatches,
        "invalid_rows": int(len(invalid)),
    }
