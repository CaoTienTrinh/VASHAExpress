"""Web Crawler công khai tuân thủ `robots.txt`, rate limit, retry 3 lần và lưu HTML gốc bất biến."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import pandas as pd

from dataengineer.common.base_collector import BaseCollector, RawBatchResult
from dataengineer.common.batch import generate_batch_id
from dataengineer.common.logger import get_logger
from dataengineer.pipeline_2_external.collectors.api_client import ResilientAPIClient
from dataengineer.pipeline_2_external.error_handling import record_collection_error
from dataengineer.pipeline_2_external.parsers import parse_html_tables_and_links
from dataengineer.raw_storage.writer import RawStorageWriter


class PoliteWebCrawler(BaseCollector):
    """Bộ thu thập trang HTML công khai: kiểm tra `robots.txt` trước khi tải, lưu HTML gốc và bảng/link đã parse."""

    def __init__(self, source_config: dict[str, Any], contract: dict[str, Any]) -> None:
        super().__init__(source_config, contract)
        self.user_agent = str(source_config.get("user_agent", "VASHAExpress-DataEngineer/1.0"))
        self.urls: list[str] = [str(u) for u in source_config.get("urls", [])]
        self.dataset_group = str(source_config.get("dataset_group", "web_crawl_data"))
        self.logger = get_logger("pipeline_2.web_crawler")
        self.writer = RawStorageWriter(contract)
        self.client = ResilientAPIClient(
            timeout_seconds=int(source_config.get("timeout_seconds", 30)),
            max_retries=int(source_config.get("max_retries", 3)),
            retry_backoff_seconds=float(source_config.get("retry_backoff_seconds", 2.0)),
            rate_limit_seconds=float(source_config.get("rate_limit_seconds", 2.0)),
            user_agent=self.user_agent,
        )

    def is_allowed_by_robots(self, url: str) -> bool:
        """Kiểm tra `robots.txt` của domain đích xem User-Agent có được phép crawl URL này không."""
        parsed = urlparse(url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        rp = RobotFileParser()
        try:
            raw_robots = self.client.get_bytes(robots_url)
            rp.parse(raw_robots.decode("utf-8", errors="replace").splitlines())
            return rp.can_fetch(self.user_agent, url)
        except Exception as exc:
            # Nếu không tải được robots.txt (vd 404), ghi log cảnh báo và mặc định cho phép
            self.logger.warning("Không đọc được %s (%s) -> tiếp tục thận trọng", robots_url, exc)
            return True

    def crawl_url(self, url: str) -> RawBatchResult:
        """Tải 1 trang HTML công khai, lưu nguyên bản `page.html` và xuất dữ liệu trích xuất vào Raw Storage."""
        batch_id = generate_batch_id(self.source_name, tag="html")

        # Bước 1: Tuân thủ robots.txt (quy tắc bắt buộc trong dataengineer-docs.md §4)
        if not self.is_allowed_by_robots(url):
            msg = f"URL bị cấm bởi robots.txt: {url}"
            record_collection_error(
                self.contract,
                batch_id=batch_id,
                source_name=self.source_name,
                stage="collection",
                error_message=msg,
                context={"url": url},
            )
            return self.writer.write_failed_batch(
                batch_id=batch_id,
                pipeline_id=self.pipeline_id,
                source_name=self.source_name,
                source_type="web_crawl",
                dataset_group=self.dataset_group,
                error_message=msg,
            )

        # Bước 2: Tải HTML gốc và parse bằng BeautifulSoup
        try:
            raw_html = self.client.get_bytes(url)
            parsed = parse_html_tables_and_links(raw_html)

            # Ưu tiên bảng đầu tiên tìm được; nếu trang không có bảng thì lưu danh sách link trích được
            if parsed["tables"]:
                extracted_df = pd.DataFrame(parsed["tables"][0])
            else:
                extracted_df = pd.DataFrame(parsed["links"])

            return self.writer.write_bytes_batch(
                batch_id=batch_id,
                pipeline_id=self.pipeline_id,
                source_name=self.source_name,
                source_type="web_crawl",
                dataset_group=self.dataset_group,
                raw_bytes=raw_html,
                original_filename="page.html",
                record_count=len(extracted_df),
                extracted_df=extracted_df if not extracted_df.empty else None,
                extracted_filename="extracted_html.parquet",
                extra_metadata={
                    "source_url": url,
                    "page_title": parsed["title"],
                    "table_count": parsed["table_count"],
                    "link_count": parsed["link_count"],
                },
            )
        except Exception as exc:
            msg = f"Lỗi crawl URL {url}: {exc}"
            record_collection_error(
                self.contract,
                batch_id=batch_id,
                source_name=self.source_name,
                stage="collection",
                error_message=msg,
                context={"url": url},
            )
            return self.writer.write_failed_batch(
                batch_id=batch_id,
                pipeline_id=self.pipeline_id,
                source_name=self.source_name,
                source_type="web_crawl",
                dataset_group=self.dataset_group,
                error_message=msg,
            )

    def collect(self, *, sample: bool = True) -> list[RawBatchResult]:
        """Crawl danh sách URL trong cấu hình (chế độ sample chỉ chạy URL đầu tiên)."""
        target_urls = self.urls[:1] if sample else self.urls
        return [self.crawl_url(url) for url in target_urls]
