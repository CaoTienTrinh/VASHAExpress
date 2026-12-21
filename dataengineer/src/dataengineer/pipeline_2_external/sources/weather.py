"""Nguồn Open-Meteo Historical Weather Archive API — thu thập thời tiết theo giờ cho 5 thành phố LaDe."""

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
from dataengineer.pipeline_2_external.error_handling import record_collection_error
from dataengineer.pipeline_2_external.parsers import parse_json_bytes
from dataengineer.raw_storage.writer import RawStorageWriter


class WeatherCollector(BaseCollector):
    """Thu thập dữ liệu thời tiết lịch sử theo giờ từ Open-Meteo (miễn phí, không cần API key)."""

    def __init__(
        self,
        source_config: dict[str, Any],
        contract: dict[str, Any],
        *,
        cities: list[str] | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> None:
        super().__init__(source_config, contract)
        self.cities_override = cities
        self.start_date_override = start_date
        self.end_date_override = end_date
        self.dataset_group = str(source_config.get("dataset_group", "weather_data"))
        self.logger = get_logger("pipeline_2.weather")
        self.writer = RawStorageWriter(contract)

        url_env = str(source_config.get("url_env", "OPEN_METEO_ARCHIVE_URL"))
        self.endpoint = os.getenv(url_env, "").strip() or str(source_config["default_url"])
        self.timezone = str(source_config.get("timezone", "Asia/Shanghai"))
        self.hourly_vars = list(
            source_config.get(
                "hourly_variables",
                ["temperature_2m", "relative_humidity_2m", "precipitation", "wind_speed_10m"],
            )
        )
        self.client = ResilientAPIClient(
            timeout_seconds=int(source_config.get("timeout_seconds", 30)),
            max_retries=int(source_config.get("max_retries", 3)),
            retry_backoff_seconds=float(source_config.get("retry_backoff_seconds", 2.0)),
            rate_limit_seconds=float(source_config.get("rate_limit_seconds", 1.0)),
            user_agent=str(source_config.get("user_agent", "VASHAExpress-DataEngineer/1.0")),
        )

    def _resolve_target_cities(self, *, sample: bool) -> list[str]:
        """Xác định danh sách thành phố chuẩn hóa (`city_std`) cần gọi API thời tiết."""
        registry = self.contract.get("city_registry") or {}
        if self.cities_override:
            return [resolve_city_std(c, self.contract) or c for c in self.cities_override]
        if sample:
            sample_list = self.source_config.get("sample_cities") or ["Yantai"]
            return [str(c) for c in sample_list if str(c) in registry]
        return list(registry.keys())

    def _resolve_date_range(self, *, sample: bool) -> tuple[str, str]:
        """Lấy khoảng ngày truy vấn theo chế độ `--sample` (7 ngày) hoặc `--full` (tháng 5–10/2022)."""
        cfg_key = "sample_date_range" if sample else "full_date_range"
        cfg_range = self.source_config.get(cfg_key) or {}
        start = self.start_date_override or str(cfg_range.get("start_date", "2022-06-01"))
        end = self.end_date_override or str(cfg_range.get("end_date", "2022-06-07"))
        return start, end

    @staticmethod
    def extract_hourly(payload: dict[str, Any], city_std: str) -> pd.DataFrame:
        """Chuyển JSON mảng theo giờ của Open-Meteo sang DataFrame đúng 6 trường raw của `weather.yaml`."""
        hourly = payload.get("hourly") or {}
        times = hourly.get("time") or []
        if not times:
            return pd.DataFrame(
                columns=["city_std", "obs_time", "temperature_c", "humidity_pct", "precipitation_mm", "wind_speed_kmh"]
            )

        return pd.DataFrame(
            {
                "city_std": city_std,
                "obs_time": times,
                "temperature_c": hourly.get("temperature_2m"),
                "humidity_pct": hourly.get("relative_humidity_2m"),
                "precipitation_mm": hourly.get("precipitation"),
                "wind_speed_kmh": hourly.get("wind_speed_10m"),
            }
        )

    def collect_city(self, city_std: str, *, start_date: str, end_date: str) -> RawBatchResult:
        """Gọi Open-Meteo Archive API cho 1 thành phố, lưu `original/response.json` và `extracted/weather_*.parquet`."""
        batch_id = generate_batch_id(self.source_name, tag=city_std.lower())
        city_info = (self.contract.get("city_registry") or {}).get(city_std)
        if not city_info or "center" not in city_info:
            msg = f"Thiếu tọa độ tâm thành phố '{city_std}' trong contract.yaml"
            return self.writer.write_failed_batch(
                batch_id=batch_id,
                pipeline_id=self.pipeline_id,
                source_name=self.source_name,
                source_type=self.source_type,
                dataset_group=self.dataset_group,
                error_message=msg,
            )

        params = {
            "latitude": city_info["center"]["lat"],
            "longitude": city_info["center"]["lng"],
            "start_date": start_date,
            "end_date": end_date,
            "hourly": ",".join(self.hourly_vars),
            "timezone": self.timezone,
        }

        try:
            raw_bytes = self.client.get_bytes(self.endpoint, params=params)
        except Exception as exc:
            msg = f"Lỗi gọi Open-Meteo API cho {city_std}: {exc}"
            record_collection_error(
                self.contract,
                batch_id=batch_id,
                source_name=self.source_name,
                stage="collection",
                error_message=msg,
                context={"city_std": city_std, "params": params},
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
            df_weather = self.extract_hourly(payload, city_std=city_std)
            return self.writer.write_bytes_batch(
                batch_id=batch_id,
                pipeline_id=self.pipeline_id,
                source_name=self.source_name,
                source_type=self.source_type,
                dataset_group=self.dataset_group,
                raw_bytes=raw_bytes,
                original_filename="response.json",
                record_count=len(df_weather),
                extracted_df=df_weather if not df_weather.empty else None,
                extracted_filename=f"weather_{city_std.lower()}.parquet",
                extra_metadata={
                    "city_std": city_std,
                    "start_date": start_date,
                    "end_date": end_date,
                    "endpoint": self.endpoint,
                },
            )
        except Exception as exc:
            msg = f"Lỗi parse/trích xuất JSON thời tiết cho {city_std}: {exc}"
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
        """Thực thi thu thập dữ liệu thời tiết cho danh sách thành phố mục tiêu."""
        cities = self._resolve_target_cities(sample=sample)
        start_date, end_date = self._resolve_date_range(sample=sample)
        return [
            self.collect_city(city, start_date=start_date, end_date=end_date)
            for city in cities
        ]


def main() -> None:
    """One-command CLI cho nguồn Open-Meteo Historical Weather API."""
    parser = argparse.ArgumentParser(
        description="Thu thập thời tiết lịch sử theo giờ (Open-Meteo) vào Raw Storage (Pipeline 2)."
    )
    parser.add_argument("--config", default=None, help="Đường dẫn tới contract.yaml")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sample", action="store_true", default=True, help="Gọi 7 ngày cho thành phố mẫu (mặc định)")
    mode.add_argument("--full", action="store_true", default=False, help="Gọi tháng 5–10/2022 cho cả 5 thành phố LaDe")
    parser.add_argument("--cities", nargs="*", default=None, help="Chỉ định thành phố (vd: Yantai Chongqing)")
    parser.add_argument("--start-date", default=None, help="Ngày bắt đầu YYYY-MM-DD (ghi đè config)")
    parser.add_argument("--end-date", default=None, help="Ngày kết thúc YYYY-MM-DD (ghi đè config)")
    args = parser.parse_args()

    contract = load_contract(args.config)
    source_cfg = load_yaml("dataengineer/configs/sources/weather_api.yaml")
    collector = WeatherCollector(
        source_cfg,
        contract,
        cities=args.cities,
        start_date=args.start_date,
        end_date=args.end_date,
    )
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
