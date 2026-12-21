"""Tiện ích ghi log chuẩn hóa ra cả console và file trong `dataengineer/data/logs/`."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from dataengineer.common.config_loader import get_repo_root


def get_logger(
    name: str,
    *,
    log_dir: str | Path | None = None,
    log_file: str = "pipeline.log",
) -> logging.Logger:
    """Khởi tạo (hoặc lấy lại) logger theo tên module với 2 handler: console và file."""
    logger = logging.getLogger(f"dataengineer.{name}")
    # Tránh gắn trùng handler nếu hàm được gọi nhiều lần cho cùng một logger
    if logger.handlers:
        return logger

    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    logger.setLevel(level)
    logger.propagate = False

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Handler 1: In log ra màn hình console
    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # Handler 2: Ghi log bền vững ra file UTF-8
    target_dir = Path(log_dir) if log_dir is not None else (get_repo_root() / "dataengineer" / "data" / "logs")
    target_dir.mkdir(parents=True, exist_ok=True)

    file_handler = logging.FileHandler(target_dir / log_file, encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger
