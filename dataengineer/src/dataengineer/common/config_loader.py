"""Đọc file cấu hình YAML, chuẩn hóa đường dẫn repo và ánh xạ tên thành phố `city_std` (quy tắc K5)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

# Tự động nạp biến môi trường từ file .env (nếu máy đã cài python-dotenv)
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


DEFAULT_CONTRACT_REL_PATH = "dataengineer/configs/contract.yaml"


def get_repo_root() -> Path:
    """Trả về đường dẫn thư mục gốc của repo (thư mục cha chứa `dataengineer/`)."""
    # Vị trí file: .../dataengineer/src/dataengineer/common/config_loader.py -> lùi 4 cấp ra gốc repo
    return Path(__file__).resolve().parents[4]


def resolve_repo_path(path: str | Path) -> Path:
    """Chuyển đường dẫn tương đối (tính từ gốc repo) thành đường dẫn tuyệt đối."""
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    return (get_repo_root() / candidate).resolve()


def load_yaml(path: str | Path) -> dict[str, Any]:
    """Đọc file YAML và trả về dict (trả về dict rỗng nếu file chưa có nội dung)."""
    resolved = resolve_repo_path(path)
    if not resolved.exists():
        raise FileNotFoundError(f"Không tìm thấy file YAML cấu hình: {resolved}")

    with resolved.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data if isinstance(data, dict) else {}


def load_contract(contract_path: str | Path | None = None) -> dict[str, Any]:
    """Đọc Data Contract trung tâm (mặc định là `dataengineer/configs/contract.yaml`)."""
    return load_yaml(contract_path or DEFAULT_CONTRACT_REL_PATH)


def get_storage_path(
    contract: dict[str, Any],
    key: str,
    *,
    create: bool = False,
) -> Path:
    """Lấy đường dẫn lưu trữ theo `key` trong `contract['storage_paths']` và tùy chọn tự tạo thư mục."""
    storage_paths = contract.get("storage_paths") or {}
    if key not in storage_paths:
        raise KeyError(f"Không tìm thấy khóa đường dẫn '{key}' trong contract.yaml")

    target = resolve_repo_path(storage_paths[key])
    if create:
        # Nếu là đường dẫn file (có đuôi mở rộng như .duckdb) thì tạo thư mục cha
        folder_to_create = target.parent if target.suffix else target
        folder_to_create.mkdir(parents=True, exist_ok=True)
    return target


def resolve_city_std(
    raw_value: str | None,
    contract: dict[str, Any],
    *,
    fallback_filename: str | None = None,
) -> str | None:
    """Chuẩn hóa tên thành phố (tiếng Anh, tiếng Trung hoặc mã trong tên file) về `city_std` (K5)."""
    registry = contract.get("city_registry") or {}

    # Bước 1: Ưu tiên đối chiếu trực tiếp từ giá trị cột `city`
    if raw_value is not None:
        token = str(raw_value).strip().lower()
        for canonical, meta in registry.items():
            aliases = {str(a).strip().lower() for a in meta.get("aliases", [])}
            code = str(meta.get("code", "")).strip().lower()
            if token == canonical.lower() or token == code or token in aliases:
                return str(canonical)

    # Bước 2: Nếu thiếu giá trị cột, suy luận mã thành phố từ tên file (vd: delivery_cq.csv -> Chongqing)
    if fallback_filename:
        stem = Path(fallback_filename).stem.lower()
        tokens = set(stem.replace("-", "_").split("_"))
        for canonical, meta in registry.items():
            code = str(meta.get("code", "")).strip().lower()
            if (code and code in tokens) or (canonical.lower() in stem):
                return str(canonical)

    return None
