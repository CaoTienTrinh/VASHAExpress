"""Theo dõi vòng đời trạng thái từng batch (`stored` -> `cleaned` -> `transformed` -> `validated` -> `loaded` / `failed`, AC-10)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from dataengineer.common.config_loader import get_storage_path
from dataengineer.common.logger import get_logger


class BatchStatusTracker:
    """Lưu và truy vấn lịch sử trạng thái batch trong `dataengineer/data/reports/batch_status.json`."""

    def __init__(self, contract: dict[str, Any]) -> None:
        self.contract = contract
        self.reports_dir = get_storage_path(contract, "reports_dir", create=True)
        self.status_file: Path = self.reports_dir / "batch_status.json"
        self.logger = get_logger("quality.batch_status")

    def _load_all(self) -> dict[str, Any]:
        if not self.status_file.exists():
            return {}
        try:
            data = json.loads(self.status_file.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def update(
        self,
        batch_id: str,
        *,
        status: str,
        pipeline_id: str | None = None,
        source_name: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Cập nhật trạng thái mới nhất của `batch_id` và lưu xuống tệp JSON."""
        all_batches = self._load_all()
        now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        entry = dict(all_batches.get(batch_id) or {"batch_id": batch_id, "created_at": now_utc})
        entry["status"] = status
        entry["updated_at"] = now_utc
        if pipeline_id:
            entry["pipeline_id"] = pipeline_id
        if source_name:
            entry["source_name"] = source_name
        if details:
            entry["details"] = {**(entry.get("details") or {}), **details}

        all_batches[batch_id] = entry
        self.status_file.write_text(
            json.dumps(all_batches, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )
        self.logger.info("Trạng thái batch %s -> %s", batch_id, status)
        return entry

    def get(self, batch_id: str) -> dict[str, Any] | None:
        """Tra cứu thông tin trạng thái của một `batch_id` cụ thể (AC-10)."""
        return self._load_all().get(batch_id)
