from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.errors import register_error_handlers
from app.core.logging import setup_logging
from app.core.middleware import register_middleware


def create_app() -> FastAPI:
    setup_logging()
    app = FastAPI(
        title="Logistics Backend API",
        version="1.0.0",
        description="Đăng nhập bằng POST /api/v1/auth/login, cookie sẽ tự được gửi kèm các request sau.",
    )
    register_middleware(app)
    register_error_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
