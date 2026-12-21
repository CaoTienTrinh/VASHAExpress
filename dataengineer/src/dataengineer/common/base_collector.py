"""Khung chuẩn (`BaseCollector`) và kết quả trả về (`RawBatchResult`) dùng chung cho Pipeline 1 & Pipeline 2."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class RawBatchResult:
    """Kết quả chuẩn hóa sau khi một collector ghi dữ liệu vào Raw Storage."""

    batch_id: str                  # Mã định danh duy nhất của batch
    pipeline_id: str               # 'pipeline_1' hoặc 'pipeline_2'
    source_name: str               # Tên nguồn dữ liệu (vd: 'lade', 'openstreetmap', 'weather')
    source_type: str               # Loại nguồn ('static_dataset', 'public_api', 'web_crawl', 'file_import')
    dataset_group: str             # Nhóm dữ liệu đích (vd: 'delivery', 'pickup', 'road_network', 'geographic_data')
    batch_dir: Path                # Thư mục lưu batch trong Raw Storage
    original_file: Path | None     # Đường dẫn tới bản gốc bất biến trong thư mục original/
    extracted_parquet: Path | None # Đường dẫn tới file Parquet đã trích (nếu có)
    metadata_path: Path            # Đường dẫn tới file metadata.json
    checksum_sha256: str | None    # Mã SHA-256 của file gốc
    record_count: int              # Tổng số bản ghi trong batch
    status: str = "stored"         # Trạng thái batch: 'stored' hoặc 'failed'
    error_message: str | None = None


class BaseCollector(ABC):
    """Lớp cơ sở trừu tượng cho mọi bộ thu thập dữ liệu (dễ mở rộng thêm nguồn mới theo AC-13)."""

    def __init__(self, source_config: dict[str, Any], contract: dict[str, Any]) -> None:
        self.source_config = source_config
        self.contract = contract
        self.source_name: str = str(source_config.get("source_name", "unknown"))
        self.pipeline_id: str = str(source_config.get("pipeline_id", "pipeline_2"))
        self.source_type: str = str(source_config.get("source_type", "unknown"))

    @abstractmethod
    def collect(self, *, sample: bool = True) -> list[RawBatchResult]:
        """Thu thập dữ liệu, lưu vào Raw Storage (bất biến) và trả về danh sách `RawBatchResult`."""
        raise NotImplementedError
