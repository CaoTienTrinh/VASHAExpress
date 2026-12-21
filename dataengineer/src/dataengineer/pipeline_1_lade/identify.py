"""Task 1.1 — Xác định danh sách file nguồn LaDe hợp lệ và loại trừ 3 file cắt mẫu ở thư mục gốc (Gate B2)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from dataengineer.common.config_loader import (
    get_storage_path,
    load_yaml,
    resolve_city_std,
    resolve_repo_path,
)
from dataengineer.common.logger import get_logger

# Mặc định dùng thành phố nhẹ nhất (Jilin ~4.5 MB delivery) khi chạy chế độ --sample
DEFAULT_SAMPLE_CITIES: tuple[str, ...] = ("Jilin",)


@dataclass(frozen=True)
class DiscoveredLaDeFile:
    """Mô tả một tệp dữ liệu LaDe đã được nhận diện từ thư mục đầu vào."""

    dataset_type: str  # 'delivery' | 'pickup' | 'road_network' | 'trajectory'
    city_std: str      # Tên thành phố chuẩn hóa (K5) hoặc 'ALL' cho file gộp nhiều thành phố
    path: Path         # Đường dẫn tuyệt đối tới tệp nguồn
    file_format: str   # 'csv' | 'pickle' | 'pickle_xz'


def _infer_lade_format(path: Path) -> str:
    """Suy luận định dạng tệp LaDe từ phần mở rộng."""
    name = path.name.lower()
    if name.endswith(".pkl.xz"):
        return "pickle_xz"
    if name.endswith(".pkl"):
        return "pickle"
    return "csv"


def _classify_lade_file(
    path: Path,
    contract: dict[str, Any],
) -> DiscoveredLaDeFile | None:
    """Phân loại một file bất kỳ thuộc 1 trong 4 nhóm nguồn chính thức của LaDe."""
    lname = path.name.lower()
    parent_name = path.parent.name.lower()

    # Nhóm 1: Giao hàng (LaDe-D)
    if lname.startswith("delivery_") and lname.endswith(".csv"):
        city_std = resolve_city_std(None, contract, fallback_filename=path.name)
        if city_std:
            return DiscoveredLaDeFile("delivery", city_std, path, "csv")

    # Nhóm 2: Lấy hàng (LaDe-P)
    if lname.startswith("pickup_") and lname.endswith(".csv"):
        city_std = resolve_city_std(None, contract, fallback_filename=path.name)
        if city_std:
            return DiscoveredLaDeFile("pickup", city_std, path, "csv")

    # Nhóm 3: Mạng lưới đường bộ tĩnh (roads.csv)
    if lname == "roads.csv" or (parent_name == "road-network" and lname.endswith(".csv")):
        return DiscoveredLaDeFile("road_network", "ALL", path, "csv")

    # Nhóm 4: Quỹ đạo shipper 20s & các file pickle trong data_with_trajectory_20s/
    if lname.endswith((".pkl", ".pkl.xz")) and (
        "trajectory" in lname or "trajectory" in parent_name
    ):
        return DiscoveredLaDeFile("trajectory", "ALL", path, _infer_lade_format(path))

    return None


def _get_excluded_filenames(
    contract: dict[str, Any],
    source_config: dict[str, Any] | None,
) -> set[str]:
    """Gom danh sách các file cắt mẫu ở thư mục gốc bắt buộc loại bỏ (Gate B2)."""
    excluded = {
        str(name).lower()
        for name in contract.get("source_of_truth", {}).get("excluded_root_sample_files", [])
    }
    if source_config:
        excluded.update(str(name).lower() for name in source_config.get("excluded_files", []))
    return excluded


def identify_lade_files(
    contract: dict[str, Any],
    source_config: dict[str, Any] | None = None,
    *,
    sample: bool = True,
    cities: Iterable[str] | None = None,
    dataset_types: Iterable[str] | None = None,
    include_trajectory_in_sample: bool = False,
) -> list[DiscoveredLaDeFile]:
    """Quét thư mục đầu vào LaDe, lọc đúng 4 nhóm chuẩn và áp dụng bộ lọc `--sample` nếu cần.

    Quy tắc:
    - Luôn loại bỏ 3 file bản cắt mẫu dư thừa ở thư mục gốc (`excluded_root_sample_files`).
    - Ở chế độ `sample=True`: mặc định chỉ chọn 1 thành phố gọn nhẹ (`Jilin` nếu không truyền `cities`)
      và bỏ qua nhánh `trajectory` (~2.18 GB) trừ khi bật `include_trajectory_in_sample=True`.
    """
    logger = get_logger("pipeline_1.identify")
    if source_config is None:
        source_config = load_yaml("dataengineer/configs/sources/lade.yaml")

    input_root = resolve_repo_path(
        source_config.get("input_root")
        or (get_storage_path(contract, "input_dir", create=True) / "lade")
    )
    if not input_root.exists():
        logger.warning("Thư mục đầu vào LaDe không tồn tại: %s", input_root)
        return []

    excluded = _get_excluded_filenames(contract, source_config)
    allowed_types = set(dataset_types) if dataset_types is not None else None

    # Xác định tập thành phố được phép chọn (chuẩn hóa về city_std)
    allowed_cities: set[str] | None = None
    if cities is not None:
        allowed_cities = {
            resolve_city_std(c, contract) or c for c in cities
        }
    elif sample:
        allowed_cities = set(DEFAULT_SAMPLE_CITIES)

    discovered: list[DiscoveredLaDeFile] = []
    for path in sorted(input_root.rglob("*")):
        if not path.is_file():
            continue

        # Bỏ qua 3 file bản cắt mẫu ở thư mục gốc theo Gate B2
        if path.name.lower() in excluded:
            logger.info("Bỏ qua file cắt mẫu dư thừa (Gate B2): %s", path.name)
            continue

        item = _classify_lade_file(path, contract)
        if item is None:
            continue

        if allowed_types is not None and item.dataset_type not in allowed_types:
            continue

        # Ở chế độ sample, mặc định bỏ qua nhóm trajectory nặng để tiết kiệm RAM/ổ đĩa
        if sample and item.dataset_type == "trajectory" and not include_trajectory_in_sample:
            continue

        # Lọc theo thành phố đối với bảng tách theo thành phố (delivery, pickup)
        if allowed_cities is not None and item.city_std != "ALL" and item.city_std not in allowed_cities:
            continue

        discovered.append(item)

    logger.info(
        "Đã nhận diện %d tệp LaDe (sample=%s, cities=%s)",
        len(discovered),
        sample,
        sorted(allowed_cities) if allowed_cities else "ALL",
    )
    return discovered
