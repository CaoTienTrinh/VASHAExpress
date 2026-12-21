"""Task 4.5 (Invalid Data Handling) — Tách dữ liệu không hợp lệ mức Cleaning (số vô cùng `inf`, tọa độ rác `(0, 0)`)."""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np
import pandas as pd


def filter_invalid_values(
    df: pd.DataFrame,
    *,
    numeric_cols: Sequence[str] = (),
    coord_zero_cols: Sequence[str] = (),
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Phát hiện và tách các bản ghi chứa giá trị phi kỹ thuật (`inf`/`-inf` hoặc cặp tọa độ `(0.0, 0.0)`).

    Lưu ý theo `dataengineer-docs.md §6`: Cleaning chỉ xử lý lỗi định dạng/kỹ thuật rõ ràng;
    các quy tắc nghiệp vụ phức tạp (như `delivery_time >= accept_time`, `city bbox`) thuộc phạm vi Task 6 (Validation).
    """
    if df.empty:
        return df.copy(), pd.DataFrame(), {"rejected_invalid_rows": 0}

    bad_mask = pd.Series(False, index=df.index)
    reason_series = pd.Series("", index=df.index, dtype="object")

    # Kiểm tra 1: Giá trị vô cùng (+inf / -inf) trên các cột số
    active_num = [c for c in numeric_cols if c in df.columns]
    if active_num:
        inf_mask = pd.Series(False, index=df.index)
        for col in active_num:
            vals = pd.to_numeric(df[col], errors="coerce")
            inf_mask = inf_mask | np.isinf(vals.to_numpy(dtype=float, na_value=0.0))
        reason_series = reason_series.where(~inf_mask, "Chứa giá trị số vô cùng (inf/-inf)")
        bad_mask = bad_mask | inf_mask

    # Kiểm tra 2: Tọa độ rác (0.0, 0.0) (Null Island) khi cột tọa độ tồn tại
    if len(coord_zero_cols) == 2 and all(c in df.columns for c in coord_zero_cols):
        c1, c2 = coord_zero_cols[0], coord_zero_cols[1]
        v1 = pd.to_numeric(df[c1], errors="coerce")
        v2 = pd.to_numeric(df[c2], errors="coerce")
        zero_coord = (v1 == 0.0) & (v2 == 0.0)
        reason_series = reason_series.where(~zero_coord, f"Tọa độ rác (0.0, 0.0) ở ({c1}, {c2})")
        bad_mask = bad_mask | zero_coord

    if not bad_mask.any():
        return df.copy(), pd.DataFrame(), {"rejected_invalid_rows": 0}

    rejected = df.loc[bad_mask].copy()
    rejected["_rule_violated"] = "INVALID_DATA_VALUE"
    rejected["_reject_reason"] = reason_series.loc[bad_mask]

    kept = df.loc[~bad_mask].copy()
    return kept, rejected, {"rejected_invalid_rows": int(len(rejected))}
