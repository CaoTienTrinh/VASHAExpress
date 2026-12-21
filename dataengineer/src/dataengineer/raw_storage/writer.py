"""Task 3 — Ghi batch dữ liệu gốc bất biến vào Raw Storage kèm SHA-256 & `metadata.json` (AC-04)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from dataengineer.common.base_collector import RawBatchResult
from dataengineer.common.config_loader import get_storage_path
from dataengineer.common.logger import get_logger
from dataengineer.common.metadata import (
    build_batch_metadata,
    compute_sha256_streaming,
    write_metadata_json,
)

# Bảng ánh xạ đuôi file sang tên định dạng chuẩn lưu trong metadata.json
_FORMAT_SUFFIXES: tuple[tuple[str, str], ...] = (
    (".pkl.xz", "pickle_xz"),
    (".pkl", "pickle"),
    (".parquet", "parquet"),
    (".json", "json"),
    (".html", "html"),
    (".htm", "html"),
    (".tsv", "tsv"),
)


def _infer_format(filename: str) -> str:
    """Suy luận định dạng file từ phần mở rộng tên tệp."""
    lower = filename.lower()
    for suffix, fmt in _FORMAT_SUFFIXES:
        if lower.endswith(suffix):
            return fmt
    return Path(filename).suffix.lstrip(".").lower() or "unknown"


class RawStorageWriter:
    """Quản lý việc ghi batch bất biến tại `raw_storage/<pipeline_id>/<source_name>/<batch_id>/`."""

    def __init__(self, contract: dict[str, Any]) -> None:
        self.contract = contract
        self.raw_root = get_storage_path(contract, "raw_storage_dir", create=True)
        self.logger = get_logger("raw_storage.writer")

    def _prepare_batch_dir(self, pipeline_id: str, source_name: str, batch_id: str) -> Path:
        """Tạo thư mục đích cho một batch mới theo đúng phân cấp pipeline -> nguồn -> batch_id."""
        batch_dir = self.raw_root / pipeline_id / source_name / batch_id
        batch_dir.mkdir(parents=True, exist_ok=True)
        return batch_dir

    @staticmethod
    def _ensure_immutable_target(original_dir: Path, filename: str) -> Path:
        """Đảm bảo không bao giờ ghi đè file gốc đã tồn tại trong `original/` (Raw Preservation)."""
        original_dir.mkdir(parents=True, exist_ok=True)
        dest = original_dir / filename
        if dest.exists():
            raise FileExistsError(f"Từ chối ghi đè file gốc bất biến: {dest}")
        return dest

    def _finalize_stored_batch(
        self,
        *,
        batch_dir: Path,
        dest_original: Path,
        batch_id: str,
        pipeline_id: str,
        source_name: str,
        source_type: str,
        dataset_group: str,
        record_count: int,
        extracted_df: Any | None = None,
        extracted_filename: str = "extracted.parquet",
        extra_metadata: dict[str, Any] | None = None,
    ) -> RawBatchResult:
        """Hoàn tất batch: tính checksum gốc, xuất Parquet trích xuất (nếu có) và ghi `metadata.json`."""
        checksum = compute_sha256_streaming(dest_original)
        files_meta: list[dict[str, Any]] = [
            {
                "path": f"original/{dest_original.name}",
                "format": _infer_format(dest_original.name),
                "size_bytes": dest_original.stat().st_size,
                "checksum_sha256": checksum,
            }
        ]

        # Nếu có DataFrame đã trích xuất (ví dụ sau bước parse JSON/HTML) thì lưu kèm ở thư mục extracted/
        extracted_path: Path | None = None
        if extracted_df is not None:
            extracted_dir = batch_dir / "extracted"
            extracted_dir.mkdir(parents=True, exist_ok=True)
            extracted_path = extracted_dir / extracted_filename
            extracted_df.to_parquet(extracted_path, index=False)
            files_meta.append(
                {
                    "path": f"extracted/{extracted_filename}",
                    "format": "parquet",
                    "size_bytes": extracted_path.stat().st_size,
                    "checksum_sha256": compute_sha256_streaming(extracted_path),
                }
            )

        metadata = build_batch_metadata(
            batch_id=batch_id,
            pipeline_id=pipeline_id,
            source_name=source_name,
            source_type=source_type,
            files=files_meta,
            record_count=record_count,
            status="stored",
            error_message=None,
            extra={"dataset_group": dataset_group, **(extra_metadata or {})},
        )
        metadata_path = write_metadata_json(batch_dir, metadata)
        self.logger.info(
            "Đã lưu raw batch %s (%s dòng, sha256=%s...)",
            batch_id,
            record_count,
            checksum[:12],
        )

        return RawBatchResult(
            batch_id=batch_id,
            pipeline_id=pipeline_id,
            source_name=source_name,
            source_type=source_type,
            dataset_group=dataset_group,
            batch_dir=batch_dir,
            original_file=dest_original,
            extracted_parquet=extracted_path,
            metadata_path=metadata_path,
            checksum_sha256=checksum,
            record_count=record_count,
            status="stored",
        )

    def write_file_batch(
        self,
        *,
        batch_id: str,
        pipeline_id: str,
        source_name: str,
        source_type: str,
        dataset_group: str,
        source_file_path: str | Path,
        record_count: int,
        extracted_df: Any | None = None,
        extracted_filename: str = "extracted.parquet",
        extra_metadata: dict[str, Any] | None = None,
    ) -> RawBatchResult:
        """Sao chép nguyên bản một file local vào `original/` và ghi `metadata.json` (dùng cho Pipeline 1 & File Import)."""
        src = Path(source_file_path)
        if not src.exists():
            raise FileNotFoundError(f"Không tìm thấy file nguồn: {src}")

        batch_dir = self._prepare_batch_dir(pipeline_id, source_name, batch_id)
        dest_original = self._ensure_immutable_target(batch_dir / "original", src.name)
        shutil.copy2(src, dest_original)

        return self._finalize_stored_batch(
            batch_dir=batch_dir,
            dest_original=dest_original,
            batch_id=batch_id,
            pipeline_id=pipeline_id,
            source_name=source_name,
            source_type=source_type,
            dataset_group=dataset_group,
            record_count=record_count,
            extracted_df=extracted_df,
            extracted_filename=extracted_filename,
            extra_metadata=extra_metadata,
        )

    def write_bytes_batch(
        self,
        *,
        batch_id: str,
        pipeline_id: str,
        source_name: str,
        source_type: str,
        dataset_group: str,
        raw_bytes: bytes,
        original_filename: str,
        record_count: int,
        extracted_df: Any | None = None,
        extracted_filename: str = "extracted.parquet",
        extra_files: dict[str, bytes | str] | None = None,
        extra_metadata: dict[str, Any] | None = None,
    ) -> RawBatchResult:
        """Lưu nguyên response thô (JSON/HTML bytes) vào `original/` kèm file phụ trợ như query (dùng cho Pipeline 2)."""
        batch_dir = self._prepare_batch_dir(pipeline_id, source_name, batch_id)
        dest_original = self._ensure_immutable_target(batch_dir / "original", original_filename)
        dest_original.write_bytes(raw_bytes)

        # Lưu thêm các file phụ trợ của lần gọi API (vd: request.overpassql)
        if extra_files:
            for rel_name, content in extra_files.items():
                aux_path = batch_dir / rel_name
                aux_path.parent.mkdir(parents=True, exist_ok=True)
                if isinstance(content, bytes):
                    aux_path.write_bytes(content)
                else:
                    aux_path.write_text(content, encoding="utf-8")

        return self._finalize_stored_batch(
            batch_dir=batch_dir,
            dest_original=dest_original,
            batch_id=batch_id,
            pipeline_id=pipeline_id,
            source_name=source_name,
            source_type=source_type,
            dataset_group=dataset_group,
            record_count=record_count,
            extracted_df=extracted_df,
            extracted_filename=extracted_filename,
            extra_metadata=extra_metadata,
        )

    def write_failed_batch(
        self,
        *,
        batch_id: str,
        pipeline_id: str,
        source_name: str,
        source_type: str,
        dataset_group: str,
        error_message: str,
    ) -> RawBatchResult:
        """Ghi nhận một batch thất bại với `status='failed'` và lý do lỗi để truy vết, không đẩy sang bước sau."""
        batch_dir = self._prepare_batch_dir(pipeline_id, source_name, batch_id)
        metadata = build_batch_metadata(
            batch_id=batch_id,
            pipeline_id=pipeline_id,
            source_name=source_name,
            source_type=source_type,
            files=[],
            record_count=0,
            status="failed",
            error_message=error_message,
            extra={"dataset_group": dataset_group},
        )
        metadata_path = write_metadata_json(batch_dir, metadata)
        self.logger.error("Đã ghi nhận batch lỗi %s: %s", batch_id, error_message)

        return RawBatchResult(
            batch_id=batch_id,
            pipeline_id=pipeline_id,
            source_name=source_name,
            source_type=source_type,
            dataset_group=dataset_group,
            batch_dir=batch_dir,
            original_file=None,
            extracted_parquet=None,
            metadata_path=metadata_path,
            checksum_sha256=None,
            record_count=0,
            status="failed",
            error_message=error_message,
        )
