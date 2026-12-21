"""Task 4.4 (Text Cleaning) — Chuẩn hóa chuỗi văn bản, cắt khoảng trắng thừa và quy đổi chuỗi rỗng/NULL về `pd.NA`."""

from __future__ import annotations

import pandas as pd

# Các chuỗi đại diện cho giá trị rỗng phổ biến trong file CSV/JSON thô
_NULL_TOKENS: frozenset[str] = frozenset({"", "null", "none", "nan", "na", "n/a"})


def clean_text_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Chuẩn hóa toàn bộ cột kiểu chuỗi (`object`/`string`): cắt khoảng trắng thừa và quy đổi token rỗng về `pd.NA`.

    Ví dụ: `"  Hanoi  "` -> `"Hanoi"`, `"NULL"` / `""` -> `pd.NA`.
    Trả về `(cleaned_df, stats_dict)` ghi nhận số ô đã chuẩn hóa.
    """
    if df.empty:
        return df.copy(), {"cells_trimmed": 0, "null_tokens_normalized": 0}

    out = df.copy()
    cells_trimmed = 0
    null_tokens_normalized = 0

    for col in out.columns:
        if not (pd.api.types.is_string_dtype(out[col]) or out[col].dtype == "object"):
            continue

        series = out[col].astype("string")
        # Bước 1: Cắt khoảng trắng đầu/cuối và gộp nhiều khoảng trắng liên tiếp thành 1 dấu cách
        stripped = series.str.strip().str.replace(r"\s+", " ", regex=True)
        changed_mask = series.notna() & stripped.notna() & (series != stripped)
        cells_trimmed += int(changed_mask.sum())

        # Bước 2: Chuyển các token giả null ("", "NULL", "None", "NaN") sang pd.NA chuẩn
        is_null_token = stripped.notna() & stripped.str.lower().isin(_NULL_TOKENS)
        null_tokens_normalized += int(is_null_token.sum())
        out[col] = stripped.mask(is_null_token, pd.NA)

    return out, {
        "cells_trimmed": cells_trimmed,
        "null_tokens_normalized": null_tokens_normalized,
    }
