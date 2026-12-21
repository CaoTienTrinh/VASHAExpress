"""Tính checksum SHA-256 theo luồng streaming, schema hash và tạo/kiểm chứng `metadata.json` (Task 1.5, 2.7, 3)."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any, Sequence

DEFAULT_HASH_CHUNK_BYTES = 1024 * 1024  # Đọc từng khối 1 MB để tránh tràn RAM với file lớn


def compute_sha256_streaming(
    file_path: str | Path,
    chunk_size: int = DEFAULT_HASH_CHUNK_BYTES,
) -> str:
    """Tính mã băm `SHA-256` theo kiểu streaming (an toàn bộ nhớ cho file hàng trăm MB)."""
    path = Path(file_path)
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(chunk_size):
            hasher.update(chunk)
    return hasher.hexdigest()


def compute_schema_hash(columns: Sequence[str]) -> str:
    """Tạo mã băm ngắn (16 ký tự) từ danh sách tên cột theo đúng thứ tự để phát hiện lệch schema."""
    normalized = "|".join(str(col).strip() for col in columns)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def build_batch_metadata(
    *,
    batch_id: str,
    pipeline_id: str,
    source_name: str,
    source_type: str,
    files: list[dict[str, Any]],
    record_count: int,
    status: str = "stored",
    error_message: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Tạo cấu trúc dict cho `metadata.json` chuẩn theo `docs/dataengineer-docs.md §5`."""
    payload: dict[str, Any] = {
        "batch_id": batch_id,
        "pipeline_id": pipeline_id,
        "source_name": source_name,
        "source_type": source_type,
        "ingestion_time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "files": files,
        "record_count": int(record_count),
        "status": status,
        "error_message": error_message,
    }
    if extra:
        payload.update(extra)
    return payload


def write_metadata_json(batch_dir: str | Path, metadata: dict[str, Any]) -> Path:
    """Ghi file `metadata.json` vào thư mục của batch trong Raw Storage."""
    target = Path(batch_dir) / "metadata.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    return target


def verify_raw_checksum(batch_dir: str | Path) -> bool:
    """Kiểm chứng toàn bộ file khai báo trong `metadata.json` vẫn khớp `checksum_sha256` gốc (AC-04)."""
    bdir = Path(batch_dir)
    meta_path = bdir / "metadata.json"
    if not meta_path.exists():
        return False

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    files = meta.get("files") or []
    if not files:
        return False

    for entry in files:
        rel_path = entry.get("path")
        expected_hash = entry.get("checksum_sha256")
        if not rel_path or not expected_hash:
            return False

        fpath = bdir / rel_path
        if not fpath.exists() or compute_sha256_streaming(fpath) != expected_hash:
            return False

    return True
