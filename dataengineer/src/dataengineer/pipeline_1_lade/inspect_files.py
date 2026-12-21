"""Task 1.2 & 1.4 + Gate B1 — Kiểm tra file, đối chiếu schema và xuất manifest + SHA-256 theo luồng streaming."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import pandas as pd

from dataengineer.common.config_loader import (
    get_repo_root,
    get_storage_path,
    load_contract,
    load_yaml,
)
from dataengineer.common.logger import get_logger
from dataengineer.common.metadata import compute_schema_hash, compute_sha256_streaming
from dataengineer.pipeline_1_lade.identify import DiscoveredLaDeFile, identify_lade_files

# Ánh xạ nhóm dữ liệu LaDe sang file schema YAML tương ứng
SCHEMA_CONFIG_MAP: dict[str, str] = {
    "delivery": "dataengineer/configs/schemas/lade_delivery.yaml",
    "pickup": "dataengineer/configs/schemas/lade_pickup.yaml",
    "road_network": "dataengineer/configs/schemas/lade_road_network.yaml",
    "trajectory": "dataengineer/configs/schemas/lade_trajectory.yaml",
}

# Ngưỡng cảnh báo file pickle lớn (500 MB) để tránh tràn RAM trên máy 8 GB khi kiểm kê
HEAVY_PICKLE_THRESHOLD_BYTES = 500 * 1024 * 1024


def detect_csv_delimiter(file_path: Path) -> str:
    """Tự động nhận diện ký tự phân tách của file CSV (`\\t` cho roads.csv, `,` cho delivery/pickup)."""
    with file_path.open("r", encoding="utf-8", errors="replace") as fh:
        header_line = fh.readline()
    if "\t" in header_line and header_line.count("\t") >= header_line.count(","):
        return "\t"
    return ","


def count_csv_rows_streaming(file_path: Path) -> int:
    """Đếm số dòng dữ liệu (trừ dòng header) bằng cách đọc từng khối nhị phân, không nạp vào RAM."""
    newline_count = 0
    with file_path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            newline_count += chunk.count(b"\n")
    return max(0, newline_count - 1)


def _load_expected_columns(item: DiscoveredLaDeFile) -> list[str]:
    """Lấy danh sách cột bắt buộc từ schema YAML (chỉ áp đặt `lade_trajectory` lên file `traj_20s`)."""
    # Hai file delivery_five_cities.pkl / pickup_five_cities.pkl thuộc nhánh quỹ đạo có bộ cột riêng
    if item.dataset_type == "trajectory" and "detailed_trajectory" not in item.path.name.lower():
        return []
    schema_path = SCHEMA_CONFIG_MAP.get(item.dataset_type)
    if not schema_path:
        return []
    schema_cfg = load_yaml(schema_path)
    return [str(c) for c in schema_cfg.get("raw_required_columns", [])]


def inspect_single_file(
    item: DiscoveredLaDeFile,
    *,
    allow_heavy_pickle: bool = False,
) -> dict[str, Any]:
    """Kiểm tra một tệp LaDe: tồn tại, định dạng, SHA-256, số dòng và đối chiếu schema (Task 1.2 & 1.4)."""
    path = item.path
    if not path.exists():
        return {
            "dataset_type": item.dataset_type,
            "city_std": item.city_std,
            "file_name": path.name,
            "file_path": path.as_posix(),
            "status": "error",
            "error_message": f"File không tồn tại: {path}",
        }

    size_bytes = path.stat().st_size
    sha256 = compute_sha256_streaming(path)
    expected_cols = _load_expected_columns(item)

    delimiter = "n/a"
    row_count: int | None = None
    actual_cols: list[str] = []
    dtypes: dict[str, str] = {}
    note: str | None = None

    try:
        if item.file_format == "csv":
            delimiter = detect_csv_delimiter(path)
            df_head = pd.read_csv(path, sep=delimiter, nrows=5, low_memory=False)
            row_count = count_csv_rows_streaming(path)
            actual_cols = [str(c).strip() for c in df_head.columns]
            dtypes = {str(col).strip(): str(dt) for col, dt in df_head.dtypes.items()}

        elif item.file_format in ("pickle", "pickle_xz"):
            if size_bytes > HEAVY_PICKLE_THRESHOLD_BYTES and not allow_heavy_pickle:
                # Bảo vệ RAM cho máy 8 GB: vẫn ghi nhận SHA-256 và dung lượng, bỏ qua nạp full DataFrame
                note = "Bỏ qua nạp full DataFrame vì file pickle > 500 MB (dùng --allow-heavy-pickle nếu muốn đọc)."
            else:
                df_obj = pd.read_pickle(path)
                row_count = len(df_obj)
                actual_cols = [str(c).strip() for c in df_obj.columns]
                dtypes = {str(col).strip(): str(dt) for col, dt in df_obj.dtypes.items()}
                del df_obj

    except Exception as exc:
        return {
            "dataset_type": item.dataset_type,
            "city_std": item.city_std,
            "file_name": path.name,
            "file_path": path.as_posix(),
            "file_format": item.file_format,
            "size_bytes": size_bytes,
            "sha256": sha256,
            "status": "error",
            "error_message": f"Không đọc được file: {exc}",
        }

    missing_cols = sorted(set(expected_cols) - set(actual_cols)) if actual_cols else []
    extra_cols = sorted(set(actual_cols) - set(expected_cols)) if expected_cols and actual_cols else []
    schema_valid = (len(missing_cols) == 0) if actual_cols else None

    return {
        "dataset_type": item.dataset_type,
        "city_std": item.city_std,
        "file_name": path.name,
        "file_path": path.as_posix(),
        "file_format": item.file_format,
        "delimiter": "\\t" if delimiter == "\t" else delimiter,
        "size_bytes": size_bytes,
        "row_count": row_count,
        "column_count": len(actual_cols),
        "columns": actual_cols,
        "dtypes": dtypes,
        "sha256": sha256,
        "schema_hash": compute_schema_hash(actual_cols) if actual_cols else None,
        "schema_valid": schema_valid,
        "missing_columns": missing_cols,
        "extra_columns": extra_cols,
        "status": "valid" if schema_valid is not False else "invalid_schema",
        "note": note,
        "error_message": None,
    }


def _write_manifest_and_checksums(
    records: list[dict[str, Any]],
    manifest_dir: Path,
) -> tuple[Path, Path]:
    """Xuất `manifest.csv` và `raw.sha256` (định dạng chuẩn `sha256sum -c`) cho Gate B1."""
    manifest_dir.mkdir(parents=True, exist_ok=True)
    repo_root = get_repo_root()

    manifest_csv = manifest_dir / "manifest.csv"
    fieldnames = [
        "dataset_type",
        "city_std",
        "file_name",
        "file_path",
        "file_format",
        "delimiter",
        "size_bytes",
        "row_count",
        "column_count",
        "sha256",
        "schema_hash",
        "schema_valid",
        "status",
    ]
    with manifest_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for rec in records:
            writer.writerow({k: rec.get(k) for k in fieldnames})

    sha_file = manifest_dir / "raw.sha256"
    sha_lines: list[str] = []
    for rec in records:
        digest = rec.get("sha256")
        if not digest:
            continue
        fpath = Path(rec["file_path"])
        try:
            rel_display = fpath.relative_to(repo_root).as_posix()
        except ValueError:
            rel_display = fpath.as_posix()
        sha_lines.append(f"{digest}  {rel_display}")

    sha_file.write_text("\n".join(sha_lines) + ("\n" if sha_lines else ""), encoding="utf-8")
    return manifest_csv, sha_file


def inspect_and_manifest_lade(
    contract_path: str | Path | None = None,
    *,
    sample: bool = True,
    cities: list[str] | None = None,
    include_trajectory_in_sample: bool = False,
    allow_heavy_pickle: bool = False,
) -> dict[str, Any]:
    """Chạy trọn gói Task 1.1, 1.2, 1.4 & Gate B1 rồi lưu báo cáo ra tệp."""
    logger = get_logger("pipeline_1.inspect_files")
    contract = load_contract(contract_path)
    source_cfg = load_yaml("dataengineer/configs/sources/lade.yaml")

    files = identify_lade_files(
        contract,
        source_cfg,
        sample=sample,
        cities=cities,
        include_trajectory_in_sample=include_trajectory_in_sample,
    )

    records = [
        inspect_single_file(item, allow_heavy_pickle=allow_heavy_pickle)
        for item in files
    ]

    manifest_dir = get_storage_path(contract, "manifest_dir", create=True)
    reports_dir = get_storage_path(contract, "reports_dir", create=True)

    manifest_csv, sha_file = _write_manifest_and_checksums(records, manifest_dir)

    report_payload = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mode": "sample" if sample else "full",
        "total_files": len(records),
        "valid_files": sum(1 for r in records if r.get("status") == "valid"),
        "invalid_or_error_files": sum(1 for r in records if r.get("status") != "valid"),
        "manifest_csv": manifest_csv.as_posix(),
        "raw_sha256": sha_file.as_posix(),
        "files": records,
    }
    schema_report_path = reports_dir / "pipeline1_schema_report.json"
    schema_report_path.write_text(
        json.dumps(report_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    logger.info(
        "Hoàn tất kiểm kê %d tệp LaDe -> %s, %s, %s",
        len(records),
        manifest_csv.name,
        sha_file.name,
        schema_report_path.name,
    )
    return report_payload


def main() -> None:
    """One-command CLI cho Task 1.2 & 1.4 (nhận --config và cờ --sample / --full)."""
    parser = argparse.ArgumentParser(
        description="Kiểm kê tệp, tính SHA-256 và đối chiếu schema cho Pipeline 1 (LaDe)."
    )
    parser.add_argument("--config", default=None, help="Đường dẫn tới contract.yaml")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sample", action="store_true", default=True, help="Chạy trên lát cắt mẫu (mặc định)")
    mode.add_argument("--full", action="store_true", default=False, help="Chạy kiểm kê toàn bộ 14 tệp LaDe")
    parser.add_argument("--cities", nargs="*", default=None, help="Lọc danh sách thành phố (vd: Jilin Chongqing)")
    parser.add_argument("--include-trajectory", action="store_true", default=False, help="Bao gồm file trajectory khi chạy sample")
    parser.add_argument("--allow-heavy-pickle", action="store_true", default=False, help="Cho phép nạp file pickle > 500 MB")
    args = parser.parse_args()

    result = inspect_and_manifest_lade(
        contract_path=args.config,
        sample=not args.full,
        cities=args.cities,
        include_trajectory_in_sample=args.include_trajectory,
        allow_heavy_pickle=args.allow_heavy_pickle,
    )
    print(
        json.dumps(
            {
                "mode": result["mode"],
                "total_files": result["total_files"],
                "valid_files": result["valid_files"],
                "invalid_or_error_files": result["invalid_or_error_files"],
                "manifest_csv": result["manifest_csv"],
                "raw_sha256": result["raw_sha256"],
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
