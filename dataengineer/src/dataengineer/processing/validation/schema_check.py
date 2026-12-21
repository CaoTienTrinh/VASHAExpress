"""Task 6.1 (Schema Validation) — Kiểm tra bảng sau transformation có đủ các cột bắt buộc trong `configs/schemas/`."""

from __future__ import annotations

from typing import Any

import pandas as pd


def check_schema(
    df: pd.DataFrame,
    schema_cfg: dict[str, Any],
) -> dict[str, Any]:
    """Đối chiếu danh sách cột thực tế với `target_columns` của schema đích.

    Nếu thiếu bất kỳ cột nào -> đánh dấu lỗi mức **batch** (`passed = False`), chặn nạp Warehouse.
    """
    target_columns = schema_cfg.get("target_columns") or {}
    expected_cols = list(target_columns.keys())
    actual_cols = list(df.columns)

    missing_cols = [c for c in expected_cols if c not in actual_cols]
    extra_cols = [c for c in actual_cols if c not in expected_cols]

    return {
        "passed": len(missing_cols) == 0,
        "expected_column_count": len(expected_cols),
        "actual_column_count": len(actual_cols),
        "missing_columns": missing_cols,
        "extra_columns": extra_cols,
    }
