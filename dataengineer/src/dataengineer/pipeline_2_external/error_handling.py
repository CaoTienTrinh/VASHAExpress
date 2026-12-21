"""Task 2.6 — Xử lý lỗi, cơ chế retry tối đa 3 lần (backoff) và xuất Error Report cho Pipeline 2."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any, Callable, TypeVar

from dataengineer.common.config_loader import get_storage_path
from dataengineer.common.logger import get_logger

T = TypeVar("T")


class ExternalIngestionError(RuntimeError):
    """Ngoại lệ chuẩn cho các lỗi thu thập/parse dữ liệu từ nguồn bên ngoài."""


def execute_with_retry(
    operation: Callable[[], T],
    *,
    max_retries: int = 3,
    backoff_seconds: float = 2.0,
    retryable_exceptions: tuple[type[BaseException], ...] = (Exception,),
    operation_name: str = "external_request",
) -> T:
    """Thực thi một thao tác mạng với số lần thử lại tối đa `max_retries` (mặc định 3 lần theo docs §4)."""
    logger = get_logger("pipeline_2.error_handling")
    attempts = max(1, int(max_retries))
    last_exc: BaseException | None = None

    for attempt in range(1, attempts + 1):
        try:
            return operation()
        except retryable_exceptions as exc:
            last_exc = exc
            if attempt >= attempts:
                break
            wait_sec = backoff_seconds * attempt
            logger.warning(
                "Lỗi ở lần thử %d/%d cho '%s': %s -> chờ %.1fs trước khi thử lại",
                attempt,
                attempts,
                operation_name,
                exc,
                wait_sec,
            )
            time.sleep(wait_sec)

    raise ExternalIngestionError(
        f"Thao tác '{operation_name}' thất bại sau {attempts} lần thử: {last_exc}"
    ) from last_exc


def record_collection_error(
    contract: dict[str, Any],
    *,
    batch_id: str,
    source_name: str,
    stage: str,
    error_message: str,
    context: dict[str, Any] | None = None,
) -> Path:
    """Ghi Error Report ra file JSON trong `dataengineer/data/reports/` để truy vết lỗi bước 2.3–2.5."""
    logger = get_logger("pipeline_2.error_handling")
    reports_dir = get_storage_path(contract, "reports_dir", create=True)
    report_path = reports_dir / f"{batch_id}_error_report.json"

    payload: dict[str, Any] = {
        "batch_id": batch_id,
        "source_name": source_name,
        "stage": stage,  # 'collection' | 'parsing' | 'extraction'
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "error_message": error_message,
        "context": context or {},
    }
    report_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.error("Đã ghi error report cho batch %s tại %s", batch_id, report_path.name)
    return report_path
