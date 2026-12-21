"""Dataset File Importer — nhập file bên ngoài đa định dạng (CSV, JSON, Parquet) vào Raw Storage (AC-03)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from dataengineer.common.base_collector import BaseCollector, RawBatchResult
from dataengineer.common.batch import generate_batch_id
from dataengineer.common.config_loader import get_storage_path
from dataengineer.common.logger import get_logger
from dataengineer.pipeline_2_external.error_handling import record_collection_error
from dataengineer.pipeline_2_external.parsers import (
    parse_csv_bytes,
    parse_json_bytes,
    parse_parquet_bytes,
)
from dataengineer.raw_storage.writer import RawStorageWriter

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset({".csv", ".json", ".parquet"})


class ExternalFileImporter(BaseCollector):
    """Tiếp nhận file dataset bên ngoài từ `dataengineer/data/input/external/` (hỗ trợ CSV, JSON, Parquet)."""

    def __init__(
        self,
        source_config: dict[str, Any],
        contract: dict[str, Any],
        *,
        input_dir: str | Path | None = None,
    ) -> None:
        super().__init__(source_config, contract)
        self.dataset_group = str(source_config.get("dataset_group", "external_file_data"))
        self.input_dir = (
            Path(input_dir)
            if input_dir is not None
            else (get_storage_path(contract, "input_dir", create=True) / "external")
        )
        self.logger = get_logger("pipeline_2.file_importer")
        self.writer = RawStorageWriter(contract)

    @staticmethod
    def _read_external_file(path: Path) -> pd.DataFrame:
        """Đọc file ngoài theo định dạng mở rộng và chuẩn hóa về DataFrame."""
        suffix = path.suffix.lower()
        raw_bytes = path.read_bytes()

        if suffix == ".csv":
            return parse_csv_bytes(raw_bytes)
        if suffix == ".parquet":
            return parse_parquet_bytes(raw_bytes)
        if suffix == ".json":
            payload = parse_json_bytes(raw_bytes)
            if isinstance(payload, list):
                return pd.DataFrame(payload)
            if isinstance(payload, dict):
                # Nếu JSON bọc mảng trong một khóa như 'records' hoặc 'data' thì tự mở rộng
                for key in ("records", "data", "elements", "items"):
                    if isinstance(payload.get(key), list):
                        return pd.DataFrame(payload[key])
                return pd.DataFrame([payload])
            raise ValueError("Nội dung JSON không phải object hoặc danh sách bản ghi hợp lệ.")

        raise ValueError(f"Định dạng file ngoài chưa hỗ trợ: {suffix}")

    def import_file(self, file_path: str | Path) -> RawBatchResult:
        """Nhập một tệp dữ liệu ngoài vào Raw Storage kèm bản trích Parquet và `metadata.json`."""
        path = Path(file_path)
        batch_id = generate_batch_id(self.source_name, tag=path.stem)

        try:
            df = self._read_external_file(path)
            return self.writer.write_file_batch(
                batch_id=batch_id,
                pipeline_id=self.pipeline_id,
                source_name=self.source_name,
                source_type="dataset_import",
                dataset_group=self.dataset_group,
                source_file_path=path,
                record_count=len(df),
                extracted_df=df if not df.empty else None,
                extracted_filename=f"{path.stem}.parquet",
            )
        except Exception as exc:
            msg = f"Lỗi nhập file ngoài {path.name}: {exc}"
            record_collection_error(
                self.contract,
                batch_id=batch_id,
                source_name=self.source_name,
                stage="parsing",
                error_message=msg,
                context={"file_path": path.as_posix()},
            )
            return self.writer.write_failed_batch(
                batch_id=batch_id,
                pipeline_id=self.pipeline_id,
                source_name=self.source_name,
                source_type="dataset_import",
                dataset_group=self.dataset_group,
                error_message=msg,
            )

    def collect(self, *, sample: bool = True) -> list[RawBatchResult]:
        """Quét toàn bộ file CSV/JSON/Parquet hợp lệ trong thư mục đầu vào ngoài."""
        if not self.input_dir.exists():
            return []

        candidates = [
            p for p in sorted(self.input_dir.rglob("*"))
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
        ]
        if sample:
            candidates = candidates[:3]
        return [self.import_file(p) for p in candidates]
