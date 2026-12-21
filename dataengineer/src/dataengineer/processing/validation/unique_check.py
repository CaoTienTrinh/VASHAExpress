"""Task 6.4 (Unique Check) — Kiểm tra khóa chính (`primary_key`) không bị trùng lặp trong batch."""

from __future__ import annotations

from typing import Any, Sequence

import pandas as pd


def check_unique_primary_key(
    df: pd.DataFrame,
    pk_cols: Sequence[str],
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Phát hiện và tách các dòng trùng khóa chính `pk_cols` sang `invalid_df` (giữ bản ghi đầu tiên hợp lệ)."""
    if df.empty or not pk_cols:
        return df.copy(), pd.DataFrame(), {"primary_key": list(pk_cols), "duplicate_rows": 0}

    active_pk = [c for c in pk_cols if c in df.columns]
    if len(active_pk) != len(pk_cols):
        return df.copy(), pd.DataFrame(), {"primary_key": list(pk_cols), "duplicate_rows": 0}

    dup_mask = df.duplicated(subset=active_pk, keep="first")
    if not dup_mask.any():
        return df.copy(), pd.DataFrame(), {"primary_key": active_pk, "duplicate_rows": 0}

    invalid = df.loc[dup_mask].copy()
    invalid["_rule_violated"] = "VALIDATION_DUPLICATE_PK"
    invalid["_reject_reason"] = f"Trùng khóa chính ({', '.join(active_pk)})"

    valid = df.loc[~dup_mask].copy()
    return valid, invalid, {
        "primary_key": active_pk,
        "duplicate_rows": int(len(invalid)),
    }
