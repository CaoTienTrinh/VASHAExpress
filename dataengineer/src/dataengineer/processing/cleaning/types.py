"""Task 4.3 (Data Type Checking) — Kiểm tra & ép kiểu cột số; tách bản ghi sai kiểu (vd 'twenty') sang Quarantine."""

from __future__ import annotations

from typing import Any, Sequence

import pandas as pd


def check_and_cast_numeric_types(
    df: pd.DataFrame,
    *,
    numeric_cols: Sequence[str],
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Ép kiểu các cột trong `numeric_cols` sang dạng số; dòng có giá trị không rỗng nhưng không parse được sẽ bị từ chối.

    Lưu ý: Giá trị đã là `null` từ trước (ví dụ cột GPS `nullable_by_design`) vẫn được giữ nguyên `NaN`, không bị từ chối.
    """
    if df.empty or not numeric_cols:
        return df.copy(), pd.DataFrame(), {"rejected_type_rows": 0, "bad_counts_by_col": {}}

    out = df.copy()
    active_cols = [c for c in numeric_cols if c in out.columns]
    if not active_cols:
        return out, pd.DataFrame(), {"rejected_type_rows": 0, "bad_counts_by_col": {}}

    bad_flags = pd.DataFrame(False, index=out.index, columns=active_cols)
    bad_counts_by_col: dict[str, int] = {}

    for col in active_cols:
        was_present = out[col].notna()
        coerced = pd.to_numeric(out[col], errors="coerce")
        # Chỉ tính là lỗi kiểu dữ liệu khi ban đầu CÓ giá trị nhưng ép sang số lại ra NaN
        col_bad = was_present & coerced.isna()
        bad_flags[col] = col_bad
        bad_counts_by_col[col] = int(col_bad.sum())
        out[col] = coerced

    bad_mask = bad_flags.any(axis=1)
    if not bad_mask.any():
        return out, pd.DataFrame(), {"rejected_type_rows": 0, "bad_counts_by_col": bad_counts_by_col}

    # Lưu giá trị gốc từ `df` (trước khi bị coerce thành NaN) vào rejected_df để giữ nguyên bằng chứng lỗi
    rejected = df.loc[bad_mask].copy()
    bad_cols_per_row = bad_flags.loc[bad_mask].apply(
        lambda row: ", ".join(col for col in active_cols if row[col]),
        axis=1,
    )
    rejected["_rule_violated"] = "INVALID_NUMERIC_TYPE"
    rejected["_reject_reason"] = "Sai kiểu dữ liệu số ở cột: " + bad_cols_per_row

    kept = out.loc[~bad_mask].copy()
    return kept, rejected, {
        "rejected_type_rows": int(len(rejected)),
        "bad_counts_by_col": bad_counts_by_col,
    }
