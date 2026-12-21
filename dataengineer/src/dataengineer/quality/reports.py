"""Xuất báo cáo chất lượng dữ liệu (Cleaning Report, Validation Report, Summary) ra JSON."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from dataengineer.common.config_loader import get_storage_path
from dataengineer.common.logger import get_logger


class QualityReporter:
    """Ghi các tệp báo cáo chất lượng JSON vào `dataengineer/data/reports/` (file-backed output)."""

    def __init__(self, contract: dict[str, Any]) -> None:
        self.contract = contract
        self.reports_dir = get_storage_path(contract, "reports_dir", create=True)
        self.logger = get_logger("quality.reports")

    def write_report(self, filename: str, payload: dict[str, Any]) -> Path:
        """Ghi một báo cáo JSON kèm dấu thời gian `generated_at` (UTC)."""
        enriched = {
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            **payload,
        }
        target_path = self.reports_dir / filename
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(
            json.dumps(enriched, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )
        self.logger.info("Đã xuất báo cáo chất lượng -> %s", target_path.name)
        return target_path
