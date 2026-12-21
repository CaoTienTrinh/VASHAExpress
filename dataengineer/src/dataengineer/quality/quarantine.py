"""Quản lý vùng cách ly dữ liệu lỗi (`Quarantine`) — cấm xóa ngầm bản ghi không hợp lệ (Phase 1 §C3 & docs §6)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from dataengineer.common.config_loader import get_storage_path
from dataengineer.common.logger import get_logger


class QuarantineManager:
    """Lưu giữ bản ghi bị từ chối ở các bước Cleaning / Transformation / Validation kèm lý do cụ thể."""

    def __init__(self, contract: dict[str, Any]) -> None:
        self.contract = contract
        self.quarantine_dir = get_storage_path(contract, "quarantine_dir", create=True)
        self.logger = get_logger("quality.quarantine")

    def store_rejected(
        self,
        rejected_df: pd.DataFrame,
        *,
        batch_id: str,
        table_name: str,
        stage: str,
        default_rule: str = "QUALITY_REJECTION",
        default_reason: str = "Vi phạm quy tắc chất lượng dữ liệu",
    ) -> Path | None:
        """Ghi `rejected_df` sang Parquet trong `dataengineer/data/quarantine/` kèm metadata truy vết.

        Trả về `None` nếu không có bản ghi nào bị từ chối.
        """
        if rejected_df is None or rejected_df.empty:
            return None

        out = rejected_df.copy()
        now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        # Giữ lại cột lý do chi tiết từng dòng nếu module trước đã gắn sẵn
        if "_rule_violated" not in out.columns:
            out["_rule_violated"] = default_rule
        if "_reject_reason" not in out.columns:
            out["_reject_reason"] = default_reason

        out["_batch_id"] = batch_id
        out["_table_name"] = table_name
        out["_stage"] = stage
        out["_quarantined_at"] = now_utc

        # Đưa tất cả cột về dạng chuỗi an toàn trước khi ghi Parquet (vì dữ liệu lỗi có thể trộn lẫn kiểu)
        for col in out.columns:
            if out[col].dtype == "object":
                out[col] = out[col].astype("string")

        target_path = self.quarantine_dir / f"{batch_id}_{stage}_quarantine.parquet"
        out.to_parquet(target_path, index=False)
        self.logger.warning(
            "Đã cách ly %d bản ghi lỗi (batch=%s, stage=%s) -> %s",
            len(out),
            batch_id,
            stage,
            target_path.name,
        )
        return target_path
