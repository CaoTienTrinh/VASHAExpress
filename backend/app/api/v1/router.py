"""Tập hợp các router xác thực, tài khoản, vai trò và sức khỏe hệ thống dưới /api/v1."""
from fastapi import APIRouter

from app.api.v1 import auth, health, roles, users

api_router = APIRouter(prefix="/api/v1")
for module in (auth, users, roles, health):
    api_router.include_router(module.router)
