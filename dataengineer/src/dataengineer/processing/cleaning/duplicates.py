"""Task 4.2 (Duplicate Detection) — Phát hiện và loại bỏ bản ghi trùng theo khóa nghiệp vụ."""

from __future__ import annotations

from typing import Sequence

import pandas as pd


def remove_duplicates(
    df: pd.DataFrame,
    *,
    key_cols: Sequence[str],
    order_by_col: str | None = None,
) -> tuple[pd.DataFrame, int]:
    """Khử trùng bản ghi dựa trên khóa nghiệp vụ `key_cols` (không xóa mù theo toàn bộ dòng).

    Nếu có `order_by_col`, sắp xếp tăng dần trước khi `drop_duplicates(keep='last')` để giữ bản ghi mới nhất.
    Trả về `(deduped_df, duplicates_removed_count)`.
    """
    if df.empty:
        return df.copy(), 0

    active_keys = [c for c in key_cols if c in df.columns]
    if not active_keys:
        return df.copy(), 0

    working = df.copy()
    if order_by_col and order_by_col in working.columns:
        working = working.sort_values(by=order_by_col, kind="mergesort", na_position="first")

    before = len(working)
    deduped = working.drop_duplicates(subset=active_keys, keep="last").reset_index(drop=True)
    removed = before - len(deduped)
    return deduped, int(removed)
