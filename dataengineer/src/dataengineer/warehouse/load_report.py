"""Tạo và lưu Load Report cho Task 7 — đối soát số dòng hợp lệ = insert + update + không đổi."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dataengineer.quality.reports import QualityReporter


def build_load_report(
    *,
    batch_id: str,
    target_table: str,
    status: str,
    metrics: dict[str, Any],
    error_message: str | None = None,
) -> dict[str, Any]:
    """Đóng gói cấu trúc Load Report chuẩn cho một lượt nạp vào PostgreSQL Data Warehouse."""
    return {
        "batch_id": batch_id,
        "target_table": target_table,
        "status": status,  # 'loaded' | 'failed'
        "loaded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "valid_rows": int(metrics.get("valid_rows", 0)),
        "inserted": int(metrics.get("inserted", 0)),
        "updated": int(metrics.get("updated", 0)),
        "unchanged": int(metrics.get("unchanged", 0)),
        "reconciled": bool(metrics.get("reconciled", False)),
        "total_rows_after": int(metrics.get("total_rows_after", 0)),
        "error_message": error_message,
    }


def write_load_report(contract: dict[str, Any], report: dict[str, Any]) -> Path:
    """Lưu Load Report JSON vào `dataengineer/data/reports/<batch_id>_load_report.json`."""
    reporter = QualityReporter(contract)
    batch_id = str(report["batch_id"])
    return reporter.write_report(f"{batch_id}_load_report.json", report)
