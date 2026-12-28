import os
import re
from contextlib import asynccontextmanager

import httpx
from dotenv import dotenv_values
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .analytics.adapter import ApiKeyAuth, DEAnalyticsAdapter
from .analytics.application import AnalyticsTimeout, AnalyticsUnavailable, GetReport, InvalidReport
from .analytics.router import router
from .core.controller_checks import validate_controllers


def register_accounts(app: FastAPI) -> None:
    # The account router imports the SQLAlchemy engine. Load it only when configured.
    from app.accounts.api.v1.router import api_router
    from app.core.errors import register_error_handlers
    from app.core.logging import setup_logging
    from app.core.middleware import register_middleware

    setup_logging()
    register_middleware(app)
    register_error_handlers(app)
    app.include_router(api_router)


def create_app(*, transport=None) -> FastAPI:
    settings = {**dotenv_values(".env"), **os.environ}
    accounts = any(settings.get(k) for k in ("DATABASE_URL", "DB_USERNAME", "DB_PASSWORD", "JWT_SECRET"))
    if accounts and "DE_BASE_URL" not in os.environ and "ANALYTICS_API_KEY" not in os.environ:
        app = FastAPI(title="VASHAExpress Accounts")
        register_accounts(app)
        validate_controllers(app)
        return app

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
    if accounts:
        register_accounts(app)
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

    validate_controllers(app)
    return app
