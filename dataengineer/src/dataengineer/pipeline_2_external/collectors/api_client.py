"""HTTP API Client có kiểm soát timeout, retry tối đa 3 lần và giãn cách tần suất gọi (rate limit)."""

from __future__ import annotations

import time
from typing import Any

import requests

from dataengineer.pipeline_2_external.error_handling import (
    ExternalIngestionError,
    execute_with_retry,
)

# Các mã HTTP tạm thời nên thử lại (429: quá tần suất, 5xx: lỗi phía máy chủ)
_RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})


class _RetryableHTTPStatusError(RuntimeError):
    """Ngoại lệ nội bộ báo hiệu mã HTTP thuộc nhóm có thể retry."""


class ResilientAPIClient:
    """Client gọi Public API an toàn, trả về trực tiếp `bytes` gốc để lưu Raw Storage."""

    def __init__(
        self,
        *,
        timeout_seconds: int = 30,
        max_retries: int = 3,
        retry_backoff_seconds: float = 2.0,
        rate_limit_seconds: float = 1.0,
        user_agent: str = "VASHAExpress-DataEngineer/1.0",
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds
        self.rate_limit_seconds = rate_limit_seconds
        self._last_call_ts: float = 0.0

        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent})

    def _respect_rate_limit(self) -> None:
        """Đảm bảo khoảng nghỉ tối thiểu giữa hai request liên tiếp để không spam máy chủ."""
        if self.rate_limit_seconds <= 0 or self._last_call_ts <= 0:
            return
        elapsed = time.monotonic() - self._last_call_ts
        if elapsed < self.rate_limit_seconds:
            time.sleep(self.rate_limit_seconds - elapsed)

    def _request_bytes(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        data: Any | None = None,
        headers: dict[str, str] | None = None,
    ) -> bytes:
        """Gửi một HTTP request kèm cơ chế retry 3 lần cho lỗi timeout/mạng/5xx."""

        def _do_call() -> bytes:
            self._respect_rate_limit()
            self._last_call_ts = time.monotonic()
            resp = self.session.request(
                method=method,
                url=url,
                params=params,
                data=data,
                headers=headers,
                timeout=self.timeout_seconds,
            )
            if resp.status_code in _RETRYABLE_STATUS_CODES:
                raise _RetryableHTTPStatusError(f"HTTP {resp.status_code} từ {url}")
            if resp.status_code >= 400:
                # Lỗi 4xx cố định (400/401/403/404) không retry vô ích, báo lỗi ngay
                raise ExternalIngestionError(
                    f"HTTP {resp.status_code} không thể retry từ {url}: {resp.text[:200]}"
                )
            return resp.content

        return execute_with_retry(
            _do_call,
            max_retries=self.max_retries,
            backoff_seconds=self.retry_backoff_seconds,
            retryable_exceptions=(requests.RequestException, _RetryableHTTPStatusError),
            operation_name=f"{method} {url}",
        )

    def get_bytes(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> bytes:
        """Gửi HTTP GET và trả về nguyên `bytes` response."""
        return self._request_bytes("GET", url, params=params, headers=headers)

    def post_bytes(
        self,
        url: str,
        *,
        data: Any | None = None,
        headers: dict[str, str] | None = None,
    ) -> bytes:
        """Gửi HTTP POST (ví dụ gửi câu truy vấn OverpassQL) và trả về nguyên `bytes` response."""
        return self._request_bytes("POST", url, data=data, headers=headers)

    def close(self) -> None:
        """Đóng HTTP session giải phóng tài nguyên."""
        self.session.close()
