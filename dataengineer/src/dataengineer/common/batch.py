"""Tạo mã định danh duy nhất cho mỗi batch (`batch_id`) và mỗi lần chạy pipeline (`run_id`)."""

from __future__ import annotations

from datetime import datetime, timezone
import re
import uuid


def _sanitize_token(value: str) -> str:
    """Làm sạch chuỗi tên nguồn/tag về dạng chữ thường an toàn cho tên thư mục."""
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip().lower()).strip("_")


def generate_batch_id(source_name: str, tag: str | None = None) -> str:
    """Sinh `batch_id` theo định dạng `<nguồn>_[tag]_<YYYYMMDD_HHMMSS>_<uid>` (UTC)."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    short_uid = uuid.uuid4().hex[:6]
    src = _sanitize_token(source_name)
    if tag:
        return f"{src}_{_sanitize_token(tag)}_{ts}_{short_uid}"
    return f"{src}_{ts}_{short_uid}"


def generate_run_id(pipeline_name: str) -> str:
    """Sinh `run_id` để gom nhóm và truy vết tất cả các batch trong cùng một lượt chạy pipeline."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    short_uid = uuid.uuid4().hex[:8]
    return f"run_{_sanitize_token(pipeline_name)}_{ts}_{short_uid}"
