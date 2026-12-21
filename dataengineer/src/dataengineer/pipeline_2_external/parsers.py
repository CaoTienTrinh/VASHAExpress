"""Task 2.4 — Bộ đọc dữ liệu đa định dạng (HTML, JSON, CSV, Parquet) từ bản gốc bytes/file (AC-03)."""

from __future__ import annotations

from io import BytesIO
import json
from typing import Any

from bs4 import BeautifulSoup
import pandas as pd


def parse_json_bytes(raw_bytes: bytes, *, encoding: str = "utf-8") -> Any:
    """Parse dữ liệu JSON từ `bytes` gốc (hỗ trợ cả object dict lẫn danh sách list)."""
    text = raw_bytes.decode(encoding)
    return json.loads(text)


def parse_csv_bytes(
    raw_bytes: bytes,
    *,
    sep: str = ",",
    encoding: str = "utf-8",
) -> pd.DataFrame:
    """Đọc dữ liệu CSV từ `bytes` gốc sang DataFrame (giữ `dtype=str` để không mất định dạng gốc)."""
    return pd.read_csv(BytesIO(raw_bytes), sep=sep, encoding=encoding, dtype=str, low_memory=False)


def parse_parquet_bytes(raw_bytes: bytes) -> pd.DataFrame:
    """Đọc dữ liệu Parquet từ `bytes` gốc sang DataFrame (dùng engine PyArrow)."""
    return pd.read_parquet(BytesIO(raw_bytes))


def parse_html_tables_and_links(
    raw_bytes: bytes,
    *,
    encoding: str = "utf-8",
) -> dict[str, Any]:
    """Parse tài liệu HTML gốc bằng BeautifulSoup: trích tiêu đề, các bảng `<table>` và danh sách link `<a>`."""
    html_text = raw_bytes.decode(encoding, errors="replace")
    soup = BeautifulSoup(html_text, "lxml")

    title = soup.title.get_text(strip=True) if soup.title else ""

    # Trích xuất các bảng HTML thành danh sách các bản ghi dict
    tables: list[list[dict[str, str]]] = []
    for table in soup.find_all("table"):
        headers = [th.get_text(strip=True) for th in table.find_all("th")]
        rows_data: list[dict[str, str]] = []
        for tr in table.find_all("tr"):
            cells = [td.get_text(strip=True) for td in tr.find_all("td")]
            if not cells:
                continue
            if headers and len(headers) == len(cells):
                rows_data.append(dict(zip(headers, cells)))
            else:
                rows_data.append({f"col_{idx}": val for idx, val in enumerate(cells)})
        if rows_data:
            tables.append(rows_data)

    # Trích xuất danh sách liên kết có thuộc tính href
    links: list[dict[str, str]] = []
    for anchor in soup.find_all("a", href=True):
        links.append(
            {
                "text": anchor.get_text(strip=True),
                "href": str(anchor["href"]).strip(),
            }
        )

    return {
        "title": title,
        "table_count": len(tables),
        "tables": tables,
        "link_count": len(links),
        "links": links,
    }
