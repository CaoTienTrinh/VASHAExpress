"""Kiểm tra các quy tắc bảo vệ Admin khi tự thao tác hoặc thao tác đồng thời."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import func, select

from app.core.exceptions import UnauthorizedError
from app.models import User
from app.services.user_service import set_status


def test_admin_cannot_disable_or_demote_self(client, admin):
    path = f"/api/v1/users/{admin.id}"
    roles = client.get("/api/v1/roles").json()["data"]
    user_role = next(role["id"] for role in roles if role["name"] == "USER")
    assert client.patch(path + "/status", json={"is_active": False}).status_code == 403
    assert client.patch(path, json={"role_id": user_role}).status_code == 403


@pytest.mark.parametrize("account_engine", ["postgresql"], indirect=True)
def test_concurrent_admin_deactivation(sessions, admin):
    """Cho hai Admin vô hiệu hóa lẫn nhau đồng thời và kiểm tra còn đúng một tài khoản hoạt động."""
    with sessions() as db:
        other = User(username="other", role_id=admin.role_id,
                     password_hash=admin.password_hash, must_change_password=False)
        db.add(other)
        db.commit()
    # Đợi cả hai session đọc xong actor trước khi cùng gọi set_status.
    ready = Barrier(2, timeout=10)

    def disable(actor_id, target_id):
        with sessions() as db:
            actor = db.get(User, actor_id)
            ready.wait()
            try:
                set_status(db, actor, target_id, False)
            except UnauthorizedError:
                return False
            return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(disable, admin.id, other.id)
        second = pool.submit(disable, other.id, admin.id)
        assert first.result() != second.result()
    with sessions() as db:
        assert db.scalar(select(func.count(User.id)).where(User.is_active.is_(True))) == 1
