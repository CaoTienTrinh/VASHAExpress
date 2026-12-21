"""Task 5.5 (Identifier Generation) — Tạo định danh ổn định (deterministic), chạy lại luôn cho cùng kết quả."""

from __future__ import annotations

import hashlib
from typing import Any


def make_deterministic_id(prefix: str, *parts: Any, length: int = 16) -> str:
    """Sinh mã định danh ổn định từ tiền tố và tập giá trị khóa (dùng SHA-256).

    Ví dụ: `make_deterministic_id('edge', 'run_1', 'bronze', 'cleaned')` -> `'edge_<16_hex>'`.
    """
    payload = "|".join("" if p is None else str(p).strip() for p in parts)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:length]
    clean_prefix = prefix.strip().lower().rstrip("_")
    return f"{clean_prefix}_{digest}" if clean_prefix else digest
