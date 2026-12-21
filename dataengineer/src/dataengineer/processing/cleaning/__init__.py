"""Task 4 — Pipeline Data Cleaning tổng hợp kèm đối soát số lượng bản ghi tuyệt đối (AC-05)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

import pandas as pd

from dataengineer.processing.cleaning.duplicates import remove_duplicates
from dataengineer.processing.cleaning.invalid import filter_invalid_values
from dataengineer.processing.cleaning.missing import handle_missing_values
from dataengineer.processing.cleaning.text import clean_text_columns
from dataengineer.processing.cleaning.types import check_and_cast_numeric_types


@dataclass
class CleaningResult:
    """Kết quả chuẩn hóa của Task 4 kèm kiểm tra đối soát: `input == cleaned + rejected + duplicates`."""

    cleaned_df: pd.DataFrame
    rejected_df: pd.DataFrame
    rows_input: int
    rows_cleaned: int
    rows_rejected: int
    rows_duplicates_removed: int
    reconciled: bool
    breakdown: dict[str, Any]


def clean_dataset(
    df: pd.DataFrame,
    *,
    required_cols: Sequence[str],
    numeric_cols: Sequence[str] = (),
    nullable_by_design: Sequence[str] = (),
    dedup_key_cols: Sequence[str] = (),
    order_by_col: str | None = None,
    coord_zero_cols: Sequence[str] = (),
) -> CleaningResult:
    """Chạy tuần tự 5 bước Cleaning: Text -> Missing -> Types -> Invalid -> Duplicates và đối soát tổng dòng."""
    rows_input = len(df)
    rejected_frames: list[pd.DataFrame] = []

    # Bước 1: Chuẩn hóa văn bản & token rỗng (không thay đổi số dòng)
    df_text, text_stats = clean_text_columns(df)

    # Bước 2: Phát hiện dữ liệu thiếu ở các cột bắt buộc (giữ nguyên cột nullable_by_design)
    df_miss, rej_miss, miss_stats = handle_missing_values(
        df_text,
        required_cols=required_cols,
        nullable_by_design=nullable_by_design,
    )
    if not rej_miss.empty:
        rejected_frames.append(rej_miss)

    # Bước 3: Kiểm tra & ép kiểu cột số (tách dòng sai kiểu như 'twenty' sang Quarantine)
    df_typed, rej_type, type_stats = check_and_cast_numeric_types(
        df_miss,
        numeric_cols=numeric_cols,
    )
    if not rej_type.empty:
        rejected_frames.append(rej_type)

    # Bước 4: Lọc giá trị phi kỹ thuật (inf/-inf, tọa độ rác 0.0/0.0)
    df_valid, rej_inv, inv_stats = filter_invalid_values(
        df_typed,
        numeric_cols=numeric_cols,
        coord_zero_cols=coord_zero_cols,
    )
    if not rej_inv.empty:
        rejected_frames.append(rej_inv)

    # Bước 5: Khử trùng theo khóa nghiệp vụ
    df_clean, dup_removed = remove_duplicates(
        df_valid,
        key_cols=dedup_key_cols,
        order_by_col=order_by_col,
    )

    rejected_df = (
        pd.concat(rejected_frames, ignore_index=True)
        if rejected_frames
        else pd.DataFrame()
    )
    rows_cleaned = len(df_clean)
    rows_rejected = len(rejected_df)
    # Công thức đối soát bắt buộc trong docs/dataengineer-docs.md §6
    reconciled = rows_input == (rows_cleaned + rows_rejected + dup_removed)

    return CleaningResult(
        cleaned_df=df_clean,
        rejected_df=rejected_df,
        rows_input=rows_input,
        rows_cleaned=rows_cleaned,
        rows_rejected=rows_rejected,
        rows_duplicates_removed=dup_removed,
        reconciled=reconciled,
        breakdown={
            "text": text_stats,
            "missing": miss_stats,
            "types": type_stats,
            "invalid": inv_stats,
            "duplicates_removed": dup_removed,
        },
    )


def clean_dataset_with_rules(
    df: pd.DataFrame,
    *,
    rules_cfg: dict[str, Any],
    dataset_group: str,
) -> CleaningResult:
    """Tiện ích đọc trực tiếp tham số làm sạch từ file YAML `configs/rules/*.yaml` theo `dataset_group`."""
    group_rules = (rules_cfg.get("cleaning") or {}).get(dataset_group)
    if not group_rules:
        raise KeyError(f"Không tìm thấy cấu hình cleaning cho nhóm '{dataset_group}' trong rules YAML.")

    return clean_dataset(
        df,
        required_cols=group_rules.get("required_columns", ()),
        numeric_cols=group_rules.get("numeric_columns", ()),
        nullable_by_design=group_rules.get("nullable_by_design", ()),
        dedup_key_cols=group_rules.get("dedup_key_columns", ()),
        order_by_col=group_rules.get("dedup_order_by"),
        coord_zero_cols=group_rules.get("coord_zero_check", ()),
    )


__all__ = [
    "CleaningResult",
    "check_and_cast_numeric_types",
    "clean_dataset",
    "clean_dataset_with_rules",
    "clean_text_columns",
    "filter_invalid_values",
    "handle_missing_values",
    "remove_duplicates",
]
