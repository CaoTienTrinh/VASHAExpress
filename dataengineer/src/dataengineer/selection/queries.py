"""Data Selection sau Data Warehouse — xuất đủ 3 chế độ (LaDe only, External only, Combined + match rate, AC-11 & AC-12)."""

from __future__ import annotations

import argparse
import json
from typing import Any

from dataengineer.common.config_loader import get_storage_path, load_contract
from dataengineer.common.logger import get_logger
from dataengineer.quality.reports import QualityReporter
from dataengineer.warehouse.connection import WarehouseConnection


class DataSelector:
    """Truy vấn PostgreSQL Data Warehouse và xuất dataset cho Data Mining vào `dataengineer/data/selected/`."""

    def __init__(self, conn: WarehouseConnection, contract: dict[str, Any]) -> None:
        self.conn = conn
        self.contract = contract
        self.selected_dir = get_storage_path(contract, "selected_dir", create=True)
        self.reporter = QualityReporter(contract)
        self.logger = get_logger("selection.queries")

    def _export_query(self, sql: str, filename: str) -> dict[str, Any]:
        """Thực thi một câu SELECT từ Warehouse và xuất ra file Parquet trong `data/selected/`."""
        df = self.conn.query_df(sql)
        target_path = self.selected_dir / filename
        df.to_parquet(target_path, index=False)
        return {"file": target_path.as_posix(), "rows": int(len(df))}

    def export_pipeline1_lade_only(self) -> dict[str, Any]:
        """Chế độ 1 (`AC-11`): Chỉ chọn dữ liệu Pipeline 1 (LaDe) độc lập."""
        return {
            "delivery": self._export_query(
                "SELECT * FROM source_lade.delivery_data ORDER BY city_std, ds, order_id",
                "lade_delivery.parquet",
            ),
            "pickup": self._export_query(
                "SELECT * FROM source_lade.pickup_data ORDER BY city_std, ds, order_id",
                "lade_pickup.parquet",
            ),
            "road_network": self._export_query(
                "SELECT * FROM source_lade.road_network ORDER BY city_std, osm_id",
                "lade_road_network.parquet",
            ),
        }

    def export_pipeline2_external_only(self) -> dict[str, Any]:
        """Chế độ 2 (`AC-11`): Chỉ chọn dữ liệu Pipeline 2 (OpenStreetMap & Open-Meteo Weather) độc lập."""
        return {
            "openstreetmap": self._export_query(
                "SELECT * FROM source_external.geographic_data ORDER BY city_std, osm_type, osm_id",
                "external_osm_poi.parquet",
            ),
            "weather": self._export_query(
                "SELECT * FROM source_external.weather_data ORDER BY city_std, obs_time",
                "external_weather.parquet",
            ),
        }

    def export_combined(self) -> dict[str, Any]:
        """Chế độ 3 (`AC-12`): Kết hợp Pipeline 1 + Pipeline 2 kèm tiêu chí liên kết và tỷ lệ ghép được (`match_rate`)."""
        # 1. Kết hợp LaDe delivery + Open-Meteo Weather theo (city_std, ds, obs_hour)
        df_weather = self.conn.query_df("SELECT * FROM source_lade.v_lade_weather_combined")
        weather_path = self.selected_dir / "combined_lade_weather.parquet"
        df_weather.to_parquet(weather_path, index=False)
        weather_match_rate = (
            round(float(df_weather["weather_matched"].mean()), 4)
            if not df_weather.empty and "weather_matched" in df_weather.columns
            else 0.0
        )

        # 2. Kết hợp LaDe delivery + OpenStreetMap POI theo (city_std, khoảng cách ~500m)
        df_osm = self.conn.query_df("SELECT * FROM source_lade.v_lade_osm_combined")
        osm_path = self.selected_dir / "combined_lade_osm.parquet"
        df_osm.to_parquet(osm_path, index=False)
        osm_match_rate = (
            round(float(df_osm["osm_matched"].mean()), 4)
            if not df_osm.empty and "osm_matched" in df_osm.columns
            else 0.0
        )

        return {
            "lade_weather": {
                "file": weather_path.as_posix(),
                "rows": int(len(df_weather)),
                "join_criteria": "(city_std, ds, EXTRACT(HOUR FROM accept_ts) = obs_hour)",
                "match_rate": weather_match_rate,
            },
            "lade_osm": {
                "file": osm_path.as_posix(),
                "rows": int(len(df_osm)),
                "join_criteria": "(city_std, ABS(lat - g.lat) <= 0.005 AND ABS(lng - g.lng) <= 0.005)",
                "match_rate": osm_match_rate,
            },
        }

    def export_all_modes(self) -> dict[str, Any]:
        """Xuất trọn bộ cả 3 chế độ lựa chọn dữ liệu và ghi báo cáo `selection_summary.json`."""
        summary = {
            "mode_1_lade_only": self.export_pipeline1_lade_only(),
            "mode_2_external_only": self.export_pipeline2_external_only(),
            "mode_3_combined": self.export_combined(),
        }
        self.reporter.write_report("selection_summary.json", summary)
        self.logger.info("Đã xuất xong dữ liệu chọn lọc (3 chế độ) vào %s", self.selected_dir)
        return summary


def main() -> None:
    """One-command CLI chạy lẻ Data Selection (`--mode all|lade|external|combined`) sau khi Warehouse đã có dữ liệu."""
    parser = argparse.ArgumentParser(
        description="Xuất dữ liệu từ PostgreSQL Data Warehouse ra data/selected/ theo 3 chế độ."
    )
    parser.add_argument("--config", default=None, help="Đường dẫn tới contract.yaml")
    parser.add_argument(
        "--mode",
        default="all",
        choices=["all", "lade", "external", "combined"],
        help="Chọn chế độ xuất: all (cả 3), lade (Pipeline 1), external (Pipeline 2), combined (kết hợp)",
    )
    args = parser.parse_args()

    contract = load_contract(args.config)
    conn = WarehouseConnection()
    try:
        selector = DataSelector(conn, contract)
        if args.mode == "lade":
            result = selector.export_pipeline1_lade_only()
        elif args.mode == "external":
            result = selector.export_pipeline2_external_only()
        elif args.mode == "combined":
            result = selector.export_combined()
        else:
            result = selector.export_all_modes()
        print(json.dumps(result, indent=2, ensure_ascii=False))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
