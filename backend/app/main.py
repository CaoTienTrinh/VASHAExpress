import os
import re
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .analytics.adapter import ApiKeyAuth, DEAnalyticsAdapter
from .analytics.application import AnalyticsTimeout, AnalyticsUnavailable, GetReport, InvalidReport
from .analytics.router import router


def create_app(*, transport=None) -> FastAPI:
    key = os.getenv("ANALYTICS_API_KEY", "")
    if not re.fullmatch("[0-9a-f]{64}", key):
        raise RuntimeError("ANALYTICS_API_KEY must be 32 bytes encoded as lowercase hex")
    url = httpx.URL(os.environ["DE_BASE_URL"])
    if url.scheme != "https" and not (
        url.scheme == "http" and url.host in {"de-fastapi", "127.0.0.1", "localhost"}
    ):
        raise RuntimeError("Use HTTPS outside the local development network")

    @asynccontextmanager
    async def lifespan(app):
        async with httpx.AsyncClient(
            base_url=url, auth=ApiKeyAuth(key), trust_env=False, follow_redirects=False,
            timeout=httpx.Timeout(10, connect=2),
            transport=transport or httpx.AsyncHTTPTransport(retries=1, trust_env=False),
        ) as client:
            app.state.get_report = GetReport(DEAnalyticsAdapter(client))
            yield

    app = FastAPI(title="VASHAExpress Backend", lifespan=lifespan)
    app.include_router(router)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.exception_handler(AnalyticsUnavailable)
    async def unavailable(request: Request, exc: AnalyticsUnavailable):
        status, code = {
            AnalyticsTimeout: (504, "ANALYTICS_TIMEOUT"),
            InvalidReport: (502, "ANALYTICS_BAD_RESPONSE"),
        }.get(type(exc), (503, "ANALYTICS_UNAVAILABLE"))
        return JSONResponse({"error": code}, status_code=status)

    return app
