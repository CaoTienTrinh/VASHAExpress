"""Task 6.2 (Required Fields) — Kiểm tra các trường có `nullable: false` không bị null (chỉ chấp nhận/từ chối, không sửa)."""

from __future__ import annotations

from typing import Any

import pandas as pd


def check_required_fields(
    df: pd.DataFrame,
    schema_cfg: dict[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Tách các dòng có giá trị `null` tại những cột khai báo `nullable: false` sang `invalid_df`."""
    if df.empty:
        return df.copy(), pd.DataFrame(), {"checked_columns": [], "invalid_rows": 0}

    target_columns = schema_cfg.get("target_columns") or {}
    required_cols = [
        col
        for col, spec in target_columns.items()
        if col in df.columns and not bool(spec.get("nullable", True))
    ]
    if not required_cols:
        return df.copy(), pd.DataFrame(), {"checked_columns": [], "invalid_rows": 0}

    null_matrix = df[required_cols].isna()
    bad_mask = null_matrix.any(axis=1)
    if not bad_mask.any():
        return df.copy(), pd.DataFrame(), {"checked_columns": required_cols, "invalid_rows": 0}

    invalid = df.loc[bad_mask].copy()
    missing_names = null_matrix.loc[bad_mask].apply(
        lambda row: ", ".join(col for col in required_cols if row[col]),
        axis=1,
    )
    invalid["_rule_violated"] = "VALIDATION_REQUIRED_FIELD"
    invalid["_reject_reason"] = "Thiếu giá trị ở trường bắt buộc: " + missing_names

    valid = df.loc[~bad_mask].copy()
    return valid, invalid, {
        "checked_columns": required_cols,
        "invalid_rows": int(len(invalid)),
    }
