"""Nguồn OpenStreetMap Overpass API — thu thập POI đô thị (amenity, shop) cho 5 thành phố LaDe (AC-02, AC-04)."""

from __future__ import annotations

import argparse
import json
import os
from typing import Any

import pandas as pd

from dataengineer.common.base_collector import BaseCollector, RawBatchResult
from dataengineer.common.batch import generate_batch_id
from dataengineer.common.config_loader import load_contract, load_yaml, resolve_city_std
from dataengineer.common.logger import get_logger
from dataengineer.pipeline_2_external.collectors.api_client import ResilientAPIClient
from dataengineer.pipeline_2_external.error_handling import (
    ExternalIngestionError,
    record_collection_error,
)
from dataengineer.pipeline_2_external.parsers import parse_json_bytes
from dataengineer.raw_storage.writer import RawStorageWriter


class OpenStreetMapCollector(BaseCollector):
    """Thu thập dữ liệu địa lý POI (`amenity`, `shop`) từ Overpass API và lưu bất biến vào Raw Storage."""

    def __init__(
        self,
        source_config: dict[str, Any],
        contract: dict[str, Any],
        *,
        cities: list[str] | None = None,
    ) -> None:
        super().__init__(source_config, contract)
        self.cities_override = cities
        self.dataset_group = str(source_config.get("dataset_group", "geographic_data"))
        self.logger = get_logger("pipeline_2.openstreetmap")
        self.writer = RawStorageWriter(contract)

        # Lấy endpoint chính từ .env (nếu có) hoặc default_url, kèm danh sách server dự phòng
        url_env = str(source_config.get("url_env", "OSM_OVERPASS_URL"))
        env_url = os.getenv(url_env, "").strip()
        primary = env_url or str(source_config["default_url"])
        fallbacks = [str(u) for u in source_config.get("fallback_urls", []) if str(u) != primary]
        self.endpoints: list[str] = [primary] + fallbacks

        self.query_template = str(source_config["query_template"])
        self.client = ResilientAPIClient(
            timeout_seconds=int(source_config.get("timeout_seconds", 60)),
            max_retries=int(source_config.get("max_retries", 3)),
            retry_backoff_seconds=float(source_config.get("retry_backoff_seconds", 2.0)),
            rate_limit_seconds=float(source_config.get("rate_limit_seconds", 1.5)),
            user_agent=str(source_config.get("user_agent", "VASHAExpress-DataEngineer/1.0")),
        )

    def _resolve_target_cities(self, *, sample: bool) -> list[str]:
        """Xác định danh sách thành phố chuẩn hóa (`city_std`) cần gọi API."""
        registry = self.contract.get("city_registry") or {}
        if self.cities_override:
            return [resolve_city_std(c, self.contract) or c for c in self.cities_override]
        if sample:
            sample_list = self.source_config.get("sample_cities") or ["Yantai"]
            return [str(c) for c in sample_list if str(c) in registry]
        return list(registry.keys())

    def _build_query(self, city_std: str) -> str:
        """Tạo câu truy vấn OverpassQL từ `osm_sample_bbox` của thành phố trong `contract.yaml`."""
        city_info = (self.contract.get("city_registry") or {}).get(city_std)
        if not city_info or "osm_sample_bbox" not in city_info:
            raise ValueError(f"Thiếu cấu hình osm_sample_bbox cho thành phố '{city_std}' trong contract.yaml")
        south, west, north, east = city_info["osm_sample_bbox"]
        return self.query_template.format(south=south, west=west, north=north, east=east).strip()

    def _fetch_with_fallback(self, query: str) -> tuple[bytes, str]:
        """Gọi lần lượt các server Overpass (chính -> dự phòng) cho tới khi nhận được JSON gốc."""
        last_error: Exception | None = None
        for endpoint in self.endpoints:
            try:
                raw_bytes = self.client.post_bytes(endpoint, data={"data": query})
                return raw_bytes, endpoint
            except Exception as exc:
                last_error = exc
                self.logger.warning("Endpoint Overpass %s thất bại: %s -> thử endpoint dự phòng", endpoint, exc)
        raise ExternalIngestionError(f"Tất cả endpoint Overpass đều thất bại: {last_error}") from last_error

    @staticmethod
    def extract_elements(payload: dict[str, Any], city_std: str) -> pd.DataFrame:
        """Trích các trường tối giản từ JSON Overpass (`osm_type`, `osm_id`, `latitude`, `longitude`, `place_name`, `category`, `subcategory`)."""
        rows: list[dict[str, Any]] = []
        for elem in payload.get("elements", []):
            lat = elem.get("lat") if elem.get("lat") is not None else elem.get("center", {}).get("lat")
            lon = elem.get("lon") if elem.get("lon") is not None else elem.get("center", {}).get("lon")
            tags = elem.get("tags") or {}

            if "amenity" in tags:
                category, subcategory = "amenity", str(tags["amenity"])
            elif "shop" in tags:
                category, subcategory = "shop", str(tags["shop"])
            else:
                category, subcategory = "poi", None

            place_name = tags.get("name:en") or tags.get("name") or None
            rows.append(
                {
                    "osm_type": str(elem.get("type", "node")),
                    "osm_id": elem.get("id"),
                    "city_std": city_std,
                    "latitude": lat,
                    "longitude": lon,
                    "place_name": str(place_name).strip() if place_name else None,
                    "category": category,
                    "subcategory": subcategory,
                }
            )
        return pd.DataFrame(rows)

    def collect_city(self, city_std: str) -> RawBatchResult:
        """Thu thập dữ liệu OSM cho 1 thành phố, lưu `original/response.json`, `request.overpassql` và `extracted/places.parquet`."""
        batch_id = generate_batch_id(self.source_name, tag=city_std.lower())
        query = self._build_query(city_std)

        try:
            raw_bytes, used_endpoint = self._fetch_with_fallback(query)
        except Exception as exc:
            msg = f"Lỗi gọi Overpass API cho {city_std}: {exc}"
            record_collection_error(
                self.contract,
                batch_id=batch_id,
                source_name=self.source_name,
                stage="collection",
                error_message=msg,
                context={"city_std": city_std, "endpoints": self.endpoints},
            )
            return self.writer.write_failed_batch(
                batch_id=batch_id,
                pipeline_id=self.pipeline_id,
                source_name=self.source_name,
                source_type=self.source_type,
                dataset_group=self.dataset_group,
                error_message=msg,
            )

        try:
            payload = parse_json_bytes(raw_bytes)
            df_places = self.extract_elements(payload, city_std=city_std)
            return self.writer.write_bytes_batch(
                batch_id=batch_id,
                pipeline_id=self.pipeline_id,
                source_name=self.source_name,
                source_type=self.source_type,
                dataset_group=self.dataset_group,
                raw_bytes=raw_bytes,
                original_filename="response.json",
                record_count=len(df_places),
                extracted_df=df_places if not df_places.empty else None,
                extracted_filename="places.parquet",
                extra_files={"request.overpassql": query},
                extra_metadata={"city_std": city_std, "endpoint": used_endpoint},
            )
        except Exception as exc:
            msg = f"Lỗi parse/trích xuất JSON OSM cho {city_std}: {exc}"
            record_collection_error(
                self.contract,
                batch_id=batch_id,
                source_name=self.source_name,
                stage="parsing",
                error_message=msg,
                context={"city_std": city_std},
            )
            return self.writer.write_failed_batch(
                batch_id=batch_id,
                pipeline_id=self.pipeline_id,
                source_name=self.source_name,
                source_type=self.source_type,
                dataset_group=self.dataset_group,
                error_message=msg,
            )

    def collect(self, *, sample: bool = True) -> list[RawBatchResult]:
        """Thực thi thu thập OpenStreetMap cho danh sách thành phố mục tiêu."""
        cities = self._resolve_target_cities(sample=sample)
        return [self.collect_city(city) for city in cities]


def main() -> None:
    """One-command CLI cho nguồn OpenStreetMap Overpass API."""
    parser = argparse.ArgumentParser(
        description="Thu thập POI OpenStreetMap (Overpass API) vào Raw Storage (Pipeline 2)."
    )
    parser.add_argument("--config", default=None, help="Đường dẫn tới contract.yaml")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sample", action="store_true", default=True, help="Chỉ gọi thành phố mẫu (mặc định: Yantai)")
    mode.add_argument("--full", action="store_true", default=False, help="Gọi đủ 5 thành phố LaDe")
    parser.add_argument("--cities", nargs="*", default=None, help="Chỉ định danh sách thành phố (vd: Yantai Chongqing)")
    args = parser.parse_args()

    contract = load_contract(args.config)
    source_cfg = load_yaml("dataengineer/configs/sources/openstreetmap.yaml")
    collector = OpenStreetMapCollector(source_cfg, contract, cities=args.cities)
    try:
        results = collector.collect(sample=not args.full)
    finally:
        collector.client.close()

    print(
        json.dumps(
            [
                {
                    "batch_id": r.batch_id,
                    "dataset_group": r.dataset_group,
                    "record_count": r.record_count,
                    "status": r.status,
                    "batch_dir": r.batch_dir.as_posix(),
                    "error_message": r.error_message,
                }
                for r in results
            ],
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
