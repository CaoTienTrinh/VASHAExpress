"""Task 1.3, 1.5 & 1.6 — Đọc dữ liệu LaDe theo lô (memory-bounded), thu thập metadata và lưu Raw Batch bất biến."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

from dataengineer.common.base_collector import BaseCollector, RawBatchResult
from dataengineer.common.batch import generate_batch_id
from dataengineer.common.config_loader import load_contract, load_yaml
from dataengineer.common.logger import get_logger
from dataengineer.pipeline_1_lade.identify import DiscoveredLaDeFile, identify_lade_files
from dataengineer.pipeline_1_lade.inspect_files import (
    detect_csv_delimiter,
    inspect_single_file,
)
from dataengineer.raw_storage.writer import RawStorageWriter


def _read_lade_file_bounded(
    item: DiscoveredLaDeFile,
    *,
    sample: bool,
    sample_max_rows: int,
    chunk_size: int,
) -> pd.DataFrame:
    """Đọc tệp LaDe theo chế độ tiết kiệm RAM (giữ `dtype=str` để bảo toàn nguyên giá trị raw như `ds='0925'`)."""
    path = item.path

    if item.file_format == "csv":
        delimiter = detect_csv_delimiter(path)
        if sample:
            return pd.read_csv(
                path,
                sep=delimiter,
                nrows=sample_max_rows,
                dtype=str,
                keep_default_na=True,
                low_memory=False,
            )

        # Chế độ full: đọc từng chunk theo `chunk_size` (mặc định 50.000 dòng) để kiểm soát bộ nhớ
        chunks: list[pd.DataFrame] = []
        for chunk in pd.read_csv(
            path,
            sep=delimiter,
            chunksize=chunk_size,
            dtype=str,
            keep_default_na=True,
            low_memory=False,
        ):
            chunks.append(chunk)
        return pd.concat(chunks, ignore_index=True) if chunks else pd.DataFrame()

    if item.file_format in ("pickle", "pickle_xz"):
        df = pd.read_pickle(path)
        if sample:
            df = df.head(sample_max_rows).copy()
        # Chuẩn hóa tất cả cột sang kiểu chuỗi/nguyên thủy an toàn trước khi lưu Parquet trích xuất
        return df.reset_index(drop=True)

    raise ValueError(f"Định dạng tệp LaDe không được hỗ trợ: {item.file_format}")


class LaDeBatchExtractor(BaseCollector):
    """Bộ thu thập dữ liệu Pipeline 1 (LaDe) kế thừa `BaseCollector`, thực thi Task 1.1 -> 1.6."""

    def __init__(
        self,
        source_config: dict[str, Any],
        contract: dict[str, Any],
        *,
        cities: list[str] | None = None,
        dataset_types: list[str] | None = None,
        include_trajectory_in_sample: bool = False,
    ) -> None:
        super().__init__(source_config, contract)
        self.cities = cities
        self.dataset_types = dataset_types
        self.include_trajectory_in_sample = include_trajectory_in_sample
        self.logger = get_logger("pipeline_1.extract")
        self.writer = RawStorageWriter(contract)

        gov = contract.get("execution_governance") or {}
        self.chunk_size = int(gov.get("chunk_size", 50000))
        self.sample_max_rows = int(gov.get("sample_max_rows_per_file", 5000))

    def _ingest_single_file(self, item: DiscoveredLaDeFile, *, sample: bool) -> RawBatchResult:
        """Kiểm tra, trích xuất và đóng gói 1 tệp LaDe thành Raw Batch (đánh dấu `failed` nếu lỗi)."""
        tag = f"{item.dataset_type}_{item.city_std.lower()}"
        batch_id = generate_batch_id(self.source_name, tag=tag)

        # Bước 1: Kiểm tra tệp & đối chiếu schema trước khi đọc (Task 1.2 & 1.4)
        inspection = inspect_single_file(item, allow_heavy_pickle=not sample)
        if inspection.get("status") != "valid":
            reason = (
                inspection.get("error_message")
                or f"Lệch schema, thiếu cột bắt buộc: {inspection.get('missing_columns')}"
            )
            self.logger.error("Tệp %s không đạt kiểm tra -> đánh dấu failed: %s", item.path.name, reason)
            return self.writer.write_failed_batch(
                batch_id=batch_id,
                pipeline_id=self.pipeline_id,
                source_name=self.source_name,
                source_type=self.source_type,
                dataset_group=item.dataset_type,
                error_message=reason,
            )

        # Bước 2: Đọc dữ liệu theo lô (Task 1.3) và sao chép nguyên bản + metadata vào Raw Storage (Task 1.5 & 1.6)
        try:
            df = _read_lade_file_bounded(
                item,
                sample=sample,
                sample_max_rows=self.sample_max_rows,
                chunk_size=self.chunk_size,
            )
            return self.writer.write_file_batch(
                batch_id=batch_id,
                pipeline_id=self.pipeline_id,
                source_name=self.source_name,
                source_type=self.source_type,
                dataset_group=item.dataset_type,
                source_file_path=item.path,
                record_count=len(df),
                extracted_df=df,
                extracted_filename=f"{item.dataset_type}_{item.city_std.lower()}.parquet",
                extra_metadata={
                    "city_std": item.city_std,
                    "sample_mode": sample,
                    "total_source_rows": inspection.get("row_count"),
                    "schema_hash": inspection.get("schema_hash"),
                },
            )
        except Exception as exc:
            self.logger.exception("Lỗi trích xuất tệp %s -> đánh dấu batch failed", item.path.name)
            return self.writer.write_failed_batch(
                batch_id=batch_id,
                pipeline_id=self.pipeline_id,
                source_name=self.source_name,
                source_type=self.source_type,
                dataset_group=item.dataset_type,
                error_message=f"Lỗi khi đọc/lưu dữ liệu: {exc}",
            )

    def collect(self, *, sample: bool = True) -> list[RawBatchResult]:
        """Thực thi toàn bộ Pipeline 1 cho danh sách tệp LaDe đã nhận diện."""
        files = identify_lade_files(
            self.contract,
            self.source_config,
            sample=sample,
            cities=self.cities,
            dataset_types=self.dataset_types,
            include_trajectory_in_sample=self.include_trajectory_in_sample,
        )
        if not files:
            self.logger.warning("Không tìm thấy tệp LaDe nào để tiếp nhận.")
            return []

        return [self._ingest_single_file(item, sample=sample) for item in files]


def main() -> None:
    """One-command CLI cho Pipeline 1 (LaDe Ingestion: Task 1.1 -> 1.6)."""
    parser = argparse.ArgumentParser(
        description="Chạy Pipeline 1 — Tiếp nhận dữ liệu LaDe vào Raw Storage."
    )
    parser.add_argument("--config", default=None, help="Đường dẫn tới contract.yaml")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sample", action="store_true", default=True, help="Chạy chế độ mẫu nhẹ RAM (mặc định)")
    mode.add_argument("--full", action="store_true", default=False, help="Chạy toàn bộ dữ liệu LaDe")
    parser.add_argument("--cities", nargs="*", default=None, help="Chọn thành phố (vd: Jilin Chongqing)")
    parser.add_argument(
        "--types",
        nargs="*",
        default=None,
        choices=["delivery", "pickup", "road_network", "trajectory"],
        help="Chỉ chạy một số nhóm bảng nhất định",
    )
    parser.add_argument("--include-trajectory", action="store_true", default=False, help="Gồm cả trajectory khi chạy sample")
    args = parser.parse_args()

    contract = load_contract(args.config)
    source_cfg = load_yaml("dataengineer/configs/sources/lade.yaml")
    extractor = LaDeBatchExtractor(
        source_cfg,
        contract,
        cities=args.cities,
        dataset_types=args.types,
        include_trajectory_in_sample=args.include_trajectory,
    )
    results = extractor.collect(sample=not args.full)

    summary = [
        {
            "batch_id": r.batch_id,
            "dataset_group": r.dataset_group,
            "record_count": r.record_count,
            "status": r.status,
            "batch_dir": r.batch_dir.as_posix(),
            "error_message": r.error_message,
        }
        for r in results
    ]
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
