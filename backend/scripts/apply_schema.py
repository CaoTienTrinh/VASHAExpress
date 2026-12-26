"""Chạy lần lượt các file SQL trong database/scripts."""
from pathlib import Path

import psycopg

from app.core.config import get_settings

SQL_DIR = Path(__file__).resolve().parent.parent / "database" / "scripts"


def main() -> None:
    url = get_settings().database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    # autocommit để BEGIN/COMMIT trong file SQL tự quản lý transaction
    with psycopg.connect(url, autocommit=True) as conn:
        for path in sorted(SQL_DIR.glob("*.sql")):
            conn.execute(path.read_text(encoding="utf-8-sig"))
            print(f"Đã chạy {path.name}")


if __name__ == "__main__":
    main()
