"""Task 4.1 (Missing Value Detection) — Phát hiện dữ liệu thiếu, tôn trọng cột `nullable_by_design` (cấm dropna ngầm)."""

from __future__ import annotations

from typing import Any, Sequence

import pandas as pd


def handle_missing_values(
    df: pd.DataFrame,
    *,
    required_cols: Sequence[str],
    nullable_by_design: Sequence[str] = (),
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Tách các dòng thiếu giá trị ở `required_cols` sang `rejected_df`, giữ nguyên `null` ở cột `nullable_by_design`.

    Trả về `(kept_df, rejected_df, missing_report)`.
    """
    if df.empty:
        return df.copy(), pd.DataFrame(), {"null_rates": {}, "rejected_missing_rows": 0}

    # Thống kê tỷ lệ thiếu (%) cho mọi cột để đưa vào Cleaning Report
    null_rates = {
        col: round(float(df[col].isna().mean()), 6)
        for col in df.columns
    }
    nullable_set = set(nullable_by_design)
    active_required = [c for c in required_cols if c in df.columns and c not in nullable_set]

    if not active_required:
        return df.copy(), pd.DataFrame(), {
            "null_rates": null_rates,
            "rejected_missing_rows": 0,
            "nullable_by_design_preserved": sorted(nullable_set & set(df.columns)),
        }

    # Đánh dấu các dòng thiếu ít nhất 1 cột bắt buộc
    missing_matrix = df[active_required].isna()
    bad_mask = missing_matrix.any(axis=1)

    if not bad_mask.any():
        return df.copy(), pd.DataFrame(), {
            "null_rates": null_rates,
            "rejected_missing_rows": 0,
            "nullable_by_design_preserved": sorted(nullable_set & set(df.columns)),
        }

    rejected = df.loc[bad_mask].copy()
    # Ghi rõ tên từng cột bắt buộc bị thiếu trên mỗi dòng lỗi để dễ tra soát trong Quarantine
    missing_cols_per_row = missing_matrix.loc[bad_mask].apply(
        lambda row: ", ".join(col for col in active_required if row[col]),
        axis=1,
    )
    rejected["_rule_violated"] = "MISSING_REQUIRED_FIELD"
    rejected["_reject_reason"] = "Thiếu trường bắt buộc: " + missing_cols_per_row

    kept = df.loc[~bad_mask].copy()
    return kept, rejected, {
        "null_rates": null_rates,
        "rejected_missing_rows": int(len(rejected)),
        "nullable_by_design_preserved": sorted(nullable_set & set(df.columns)),
    }
