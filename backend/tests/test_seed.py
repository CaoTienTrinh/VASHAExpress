"""Kiểm tra chạy lại seed vẫn giữ dữ liệu khởi tạo nhất quán."""
from sqlalchemy import select

from app.core.constants import ESSENTIAL_ADMIN_PERMISSIONS
from app.db import seed
from app.models import Role, User


def test_repeat_seed(sessions):
    with sessions() as db:
        original = db.scalar(select(User)).password_hash
    seed.main()
    with sessions() as db:
        user = db.scalars(select(User)).one()
        assert user.password_hash == original
        assert user.is_active and user.must_change_password and user.created_by is None
        roles = {r.name: {p.code for p in r.permissions} for r in db.scalars(select(Role))}
        assert roles == {"ADMIN": ESSENTIAL_ADMIN_PERMISSIONS, "USER": set()}
