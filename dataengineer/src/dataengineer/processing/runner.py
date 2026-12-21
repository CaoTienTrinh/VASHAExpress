"""Master Pipeline Orchestrator — Chạy đầu-cuối Pipeline 1 + Pipeline 2 (cô lập lỗi AC-09) -> Warehouse -> Selection."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

from dataengineer.common.base_collector import RawBatchResult
from dataengineer.common.batch import generate_run_id
from dataengineer.common.config_loader import get_storage_path, load_contract, load_yaml
from dataengineer.common.logger import get_logger
from dataengineer.pipeline_1_lade.extract import LaDeBatchExtractor
from dataengineer.pipeline_1_lade.inspect_files import inspect_and_manifest_lade
from dataengineer.pipeline_2_external.sources.openstreetmap import OpenStreetMapCollector
from dataengineer.pipeline_2_external.sources.weather import WeatherCollector
from dataengineer.processing.cleaning import clean_dataset_with_rules
from dataengineer.processing.transformation import transform_dataset
from dataengineer.processing.validation import validate_dataset
from dataengineer.quality import BatchStatusTracker, QuarantineManager, QualityReporter
from dataengineer.selection import DataSelector
from dataengineer.warehouse import WarehouseConnection, WarehouseLoader

# Cấu hình ánh xạ nhóm dữ liệu sang file schema & rules YAML tương ứng
DATASET_CONFIG_MAP: dict[str, dict[str, str]] = {
    "delivery": {
        "schema": "dataengineer/configs/schemas/lade_delivery.yaml",
        "rules": "dataengineer/configs/rules/lade_rules.yaml",
    },
    "pickup": {
        "schema": "dataengineer/configs/schemas/lade_pickup.yaml",
        "rules": "dataengineer/configs/rules/lade_rules.yaml",
    },
    "road_network": {
        "schema": "dataengineer/configs/schemas/lade_road_network.yaml",
        "rules": "dataengineer/configs/rules/lade_rules.yaml",
    },
    "trajectory": {
        "schema": "dataengineer/configs/schemas/lade_trajectory.yaml",
        "rules": "dataengineer/configs/rules/lade_rules.yaml",
    },
    "geographic_data": {
        "schema": "dataengineer/configs/schemas/openstreetmap.yaml",
        "rules": "dataengineer/configs/rules/openstreetmap_rules.yaml",
    },
    "weather_data": {
        "schema": "dataengineer/configs/schemas/weather.yaml",
        "rules": "dataengineer/configs/rules/weather_rules.yaml",
    },
}


class MultiSourcePipelineRunner:
    """Bộ điều phối tổng: chạy độc lập Pipeline 1 & 2, xử lý Cleaning -> Transform -> Validate -> Load PostgreSQL."""

    def __init__(
        self,
        contract_path: str | Path | None = None,
        *,
        database_url: str | None = None,
    ) -> None:
        self.contract = load_contract(contract_path)
        self.logger = get_logger("processing.runner")
        self.quarantine = QuarantineManager(self.contract)
        self.reporter = QualityReporter(self.contract)
        self.status_tracker = BatchStatusTracker(self.contract)

        self.cleaned_dir = get_storage_path(self.contract, "processed_cleaned_dir", create=True)
        self.transformed_dir = get_storage_path(self.contract, "processed_transformed_dir", create=True)
        self.valid_dir = get_storage_path(self.contract, "processed_valid_dir", create=True)

        self.conn = WarehouseConnection(database_url=database_url)
        self.loader = WarehouseLoader(self.conn, self.contract)
        self.loader.initialize_schema()

    def _register_default_sources(self) -> None:
        """Đăng ký 3 nguồn chuẩn (LaDe, OpenStreetMap, Weather) vào `metadata.data_sources`."""
        sources = [
            ("lade", "pipeline_1", "static_dataset", "Cainiao-AI/LaDe Last-Mile Delivery & Pickup Benchmark"),
            ("openstreetmap", "pipeline_2", "public_api", "OpenStreetMap Overpass Urban POI (amenity, shop)"),
            ("weather", "pipeline_2", "public_api", "Open-Meteo Historical Hourly Weather Archive"),
        ]
        for name, pid, stype, desc in sources:
            self.loader.register_data_source(
                source_name=name,
                pipeline_id=pid,
                source_type=stype,
                description=desc,
            )

    def process_raw_batch(self, raw_batch: RawBatchResult) -> dict[str, Any]:
        """Xử lý trọn vẹn 1 Raw Batch: Task 4 (Clean) -> Task 5 (Transform) -> Task 6 (Validate) -> Task 7 (Load)."""
        # Ghi nhận batch vào bảng metadata.ingestion_batches ngay từ đầu
        self.loader.upsert_ingestion_batch(
            batch_id=raw_batch.batch_id,
            pipeline_id=raw_batch.pipeline_id,
            source_name=raw_batch.source_name,
            dataset_group=raw_batch.dataset_group,
            raw_path=raw_batch.batch_dir.as_posix(),
            checksum_sha256=raw_batch.checksum_sha256,
            record_count=raw_batch.record_count,
            status=raw_batch.status,
            error_message=raw_batch.error_message,
        )

        # Nếu batch đã thất bại ngay từ bước ingestion hoặc không có dữ liệu trích xuất -> dừng tại đây
        if raw_batch.status != "stored" or raw_batch.extracted_parquet is None:
            self.status_tracker.update(
                raw_batch.batch_id,
                status="failed",
                pipeline_id=raw_batch.pipeline_id,
                source_name=raw_batch.source_name,
                details={"reason": raw_batch.error_message},
            )
            return {
                "batch_id": raw_batch.batch_id,
                "dataset_group": raw_batch.dataset_group,
                "status": "failed",
                "reason": raw_batch.error_message or "Không có file Parquet trích xuất từ Raw Batch",
            }

        cfg_paths = DATASET_CONFIG_MAP[raw_batch.dataset_group]
        schema_cfg = load_yaml(cfg_paths["schema"])
        rules_cfg = load_yaml(cfg_paths["rules"])
        target_schema = str(schema_cfg["target_schema"])
        target_table = str(schema_cfg["table_name"])
        pk_cols = list(schema_cfg["primary_key"])

        df_raw = pd.read_parquet(raw_batch.extracted_parquet)
        source_filename = raw_batch.original_file.name if raw_batch.original_file else raw_batch.dataset_group

        # --- Task 4: Data Cleaning ---
        clean_res = clean_dataset_with_rules(
            df_raw,
            rules_cfg=rules_cfg,
            dataset_group=raw_batch.dataset_group,
        )
        clean_res.cleaned_df.to_parquet(self.cleaned_dir / f"{raw_batch.batch_id}_cleaned.parquet", index=False)
        self.quarantine.store_rejected(
            clean_res.rejected_df,
            batch_id=raw_batch.batch_id,
            table_name=target_table,
            stage="cleaning",
        )
        self.reporter.write_report(
            f"{raw_batch.batch_id}_cleaning_report.json",
            {
                "batch_id": raw_batch.batch_id,
                "rows_input": clean_res.rows_input,
                "rows_cleaned": clean_res.rows_cleaned,
                "rows_rejected": clean_res.rows_rejected,
                "rows_duplicates_removed": clean_res.rows_duplicates_removed,
                "reconciled": clean_res.reconciled,
                "breakdown": clean_res.breakdown,
            },
        )
        self.loader.log_stage(
            batch_id=raw_batch.batch_id,
            stage="cleaning",
            status="completed",
            rows_in=clean_res.rows_input,
            rows_out=clean_res.rows_cleaned,
            rows_rejected=clean_res.rows_rejected,
        )

        # --- Task 5: Data Transformation ---
        trf_res = transform_dataset(
            clean_res.cleaned_df,
            dataset_type=raw_batch.dataset_group,
            contract=self.contract,
            batch_id=raw_batch.batch_id,
            source_file=source_filename,
            schema_cfg=schema_cfg,
        )
        trf_res.transformed_df.to_parquet(
            self.transformed_dir / f"{raw_batch.batch_id}_transformed.parquet",
            index=False,
        )
        self.quarantine.store_rejected(
            trf_res.rejected_df,
            batch_id=raw_batch.batch_id,
            table_name=target_table,
            stage="transformation",
        )
        self.loader.log_stage(
            batch_id=raw_batch.batch_id,
            stage="transformation",
            status="completed",
            rows_in=trf_res.rows_input,
            rows_out=trf_res.rows_transformed,
            rows_rejected=trf_res.rows_rejected,
        )

        # --- Task 6: Data Validation ---
        val_res = validate_dataset(
            trf_res.transformed_df,
            dataset_type=raw_batch.dataset_group,
            schema_cfg=schema_cfg,
            rules_cfg=rules_cfg,
            contract=self.contract,
        )
        self.quarantine.store_rejected(
            val_res.invalid_df,
            batch_id=raw_batch.batch_id,
            table_name=target_table,
            stage="validation",
        )
        self.reporter.write_report(
            f"{raw_batch.batch_id}_validation_report.json",
            {
                "batch_id": raw_batch.batch_id,
                "batch_passed": val_res.batch_passed,
                "rows_input": val_res.rows_input,
                "rows_valid": val_res.rows_valid,
                "rows_invalid": val_res.rows_invalid,
                "fail_rate": val_res.fail_rate,
                "fail_threshold": val_res.fail_threshold,
                "batch_fail_reasons": val_res.batch_fail_reasons,
                "reconciled": val_res.reconciled,
                "checks_summary": val_res.checks_summary,
            },
        )
        self.loader.log_stage(
            batch_id=raw_batch.batch_id,
            stage="validation",
            status="passed" if val_res.batch_passed else "failed",
            rows_in=val_res.rows_input,
            rows_out=val_res.rows_valid,
            rows_rejected=val_res.rows_invalid,
            message="; ".join(val_res.batch_fail_reasons) or None,
        )

        # Nếu batch lỗi nặng (fail_rate > 5%, thiếu cột hoặc 0 dòng hợp lệ) -> CHẶN nạp Warehouse
        if not val_res.batch_passed:
            err_text = "; ".join(val_res.batch_fail_reasons)
            self.loader.upsert_ingestion_batch(
                batch_id=raw_batch.batch_id,
                pipeline_id=raw_batch.pipeline_id,
                source_name=raw_batch.source_name,
                dataset_group=raw_batch.dataset_group,
                raw_path=raw_batch.batch_dir.as_posix(),
                checksum_sha256=raw_batch.checksum_sha256,
                record_count=raw_batch.record_count,
                status="failed",
                error_message=err_text,
            )
            self.status_tracker.update(
                raw_batch.batch_id,
                status="failed",
                pipeline_id=raw_batch.pipeline_id,
                source_name=raw_batch.source_name,
                details={"reason": err_text},
            )
            return {
                "batch_id": raw_batch.batch_id,
                "dataset_group": raw_batch.dataset_group,
                "status": "failed",
                "reason": err_text,
            }

        # --- Task 7: Load Data Warehouse (PostgreSQL) ---
        val_res.valid_df.to_parquet(self.valid_dir / f"{raw_batch.batch_id}_valid.parquet", index=False)
        load_rep = self.loader.load_validated_batch(
            val_res.valid_df,
            batch_id=raw_batch.batch_id,
            target_schema=target_schema,
            target_table=target_table,
            pk_cols=pk_cols,
        )
        final_status = str(load_rep["status"])
        self.loader.upsert_ingestion_batch(
            batch_id=raw_batch.batch_id,
            pipeline_id=raw_batch.pipeline_id,
            source_name=raw_batch.source_name,
            dataset_group=raw_batch.dataset_group,
            raw_path=raw_batch.batch_dir.as_posix(),
            checksum_sha256=raw_batch.checksum_sha256,
            record_count=val_res.rows_valid,
            status=final_status,
            error_message=load_rep.get("error_message"),
        )
        self.status_tracker.update(
            raw_batch.batch_id,
            status=final_status,
            pipeline_id=raw_batch.pipeline_id,
            source_name=raw_batch.source_name,
            details={"target": f"{target_schema}.{target_table}", "load_report": load_rep},
        )
        return {
            "batch_id": raw_batch.batch_id,
            "dataset_group": raw_batch.dataset_group,
            "status": final_status,
            "load_report": load_rep,
        }

    def run_all(
        self,
        *,
        sample: bool = True,
        cities: list[str] | None = None,
        run_pipeline_1: bool = True,
        run_pipeline_2: bool = True,
        custom_collectors_p2: list[Any] | None = None,
    ) -> dict[str, Any]:
        """Chạy độc lập Pipeline 1 và Pipeline 2 (Failure Isolation AC-09) rồi xuất Data Selection."""
        run_id = generate_run_id("multisource")
        self._register_default_sources()

        summary: dict[str, Any] = {
            "run_id": run_id,
            "mode": "sample" if sample else "full",
            "pipeline_1": {"status": "skipped", "batches": []},
            "pipeline_2": {"status": "skipped", "batches": [], "errors": []},
            "selection": {},
        }

        # --- Khối cô lập 1: Pipeline 1 (LaDe) ---
        if run_pipeline_1:
            try:
                inspect_and_manifest_lade(sample=sample, cities=cities)
                lade_cfg = load_yaml("dataengineer/configs/sources/lade.yaml")
                p1_extractor = LaDeBatchExtractor(lade_cfg, self.contract, cities=cities)
                raw_batches_p1 = p1_extractor.collect(sample=sample)
                p1_outcomes = [self.process_raw_batch(b) for b in raw_batches_p1]
                summary["pipeline_1"] = {"status": "completed", "batches": p1_outcomes}
            except Exception as exc:
                self.logger.exception("Pipeline 1 gặp lỗi (được cô lập hoàn toàn khỏi Pipeline 2)")
                summary["pipeline_1"] = {"status": "failed", "error": str(exc), "batches": []}

        # --- Khối cô lập 2: Pipeline 2 (External Sources) ---
        if run_pipeline_2:
            p2_outcomes: list[dict[str, Any]] = []
            p2_errors: list[str] = []
            collectors = custom_collectors_p2
            if collectors is None:
                osm_cfg = load_yaml("dataengineer/configs/sources/openstreetmap.yaml")
                w_cfg = load_yaml("dataengineer/configs/sources/weather_api.yaml")
                collectors = [
                    OpenStreetMapCollector(osm_cfg, self.contract, cities=cities),
                    WeatherCollector(w_cfg, self.contract, cities=cities),
                ]

            for col in collectors:
                try:
                    for rb in col.collect(sample=sample):
                        p2_outcomes.append(self.process_raw_batch(rb))
                except Exception as exc:
                    self.logger.error("Collector ngoài '%s' lỗi (được cô lập): %s", col.source_name, exc)
                    p2_errors.append(f"{col.source_name}: {exc}")

            p2_status = "completed" if not p2_errors else ("partial_completed" if p2_outcomes else "failed")
            summary["pipeline_2"] = {"status": p2_status, "batches": p2_outcomes, "errors": p2_errors}

        # --- Data Selection (3 chế độ sau Warehouse) ---
        selector = DataSelector(self.conn, self.contract)
        summary["selection"] = selector.export_all_modes()

        self.reporter.write_report(f"{run_id}_master_summary.json", summary)
        return summary

    def close(self) -> None:
        """Đóng kết nối PostgreSQL an toàn."""
        self.conn.close()


def main() -> None:
    """One-command CLI chạy toàn bộ hệ thống (Pipeline 1 + Pipeline 2 -> PostgreSQL -> Selection)."""
    parser = argparse.ArgumentParser(description="Chạy toàn bộ Multi-Source Data Engineering Pipeline.")
    parser.add_argument("--config", default=None, help="Đường dẫn tới contract.yaml")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sample", action="store_true", default=True, help="Chạy chế độ mẫu nhẹ RAM (mặc định)")
    mode.add_argument("--full", action="store_true", default=False, help="Chạy toàn bộ dữ liệu")
    parser.add_argument("--cities", nargs="*", default=None, help="Chọn thành phố cụ thể (vd: Jilin Chongqing)")
    parser.add_argument("--skip-p1", action="store_true", default=False, help="Bỏ qua Pipeline 1 (chỉ chạy Pipeline 2)")
    parser.add_argument("--skip-p2", action="store_true", default=False, help="Bỏ qua Pipeline 2 (chỉ chạy Pipeline 1)")
    args = parser.parse_args()

    runner = MultiSourcePipelineRunner(args.config)
    try:
        res = runner.run_all(
            sample=not args.full,
            cities=args.cities,
            run_pipeline_1=not args.skip_p1,
            run_pipeline_2=not args.skip_p2,
        )
        print(
            json.dumps(
                {
                    "run_id": res["run_id"],
                    "mode": res["mode"],
                    "pipeline_1_status": res["pipeline_1"]["status"],
                    "pipeline_1_batches": len(res["pipeline_1"]["batches"]),
                    "pipeline_2_status": res["pipeline_2"]["status"],
                    "pipeline_2_batches": len(res["pipeline_2"]["batches"]),
                    "selection": res["selection"],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    finally:
        runner.close()


if __name__ == "__main__":
    main()
