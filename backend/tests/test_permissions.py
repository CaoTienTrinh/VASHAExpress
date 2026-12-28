"""Kiểm tra API quản trị yêu cầu đồng thời vai trò Admin và đúng quyền."""
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core import constants as c
from app.core.exceptions import ForbiddenError
from app.models import Permission, Role, User
from app.services.guards import lock_admin_operation


@pytest.mark.parametrize("name", ["USER", "CUSTOM"])
def test_non_admin_with_all_permissions_is_denied(client, sessions, admin, name):
    with sessions() as db:
        role = db.scalar(select(Role).where(Role.name == name)) or Role(name=name)
        role.permissions = list(db.scalars(select(Permission)))
        db.get(User, admin.id).role = role
        db.commit()

    assert client.get("/api/v1/users/me").status_code == 200
    target = uuid4()
    requests = [
        ("POST", "users", dict(username="new", full_name="Name", password="test-only", role_id=str(role.id))),
        ("GET", "users", None),
        ("GET", f"users/{target}", None),
        ("PATCH", f"users/{target}", {"full_name": "New"}),
        ("PATCH", f"users/{target}/status", {"is_active": False}),
        ("GET", "roles", None),
        ("GET", f"roles/{target}", None),
        ("POST", "roles", {"name": "Staff"}),
        ("PATCH", f"roles/{target}", {"name": "Staff"}),
        ("DELETE", f"roles/{target}", None),
        ("GET", "permissions", None),
        ("GET", f"roles/{target}/permissions", None),
        ("PUT", f"roles/{target}/permissions", {"permission_ids": []}),
    ]
    for method, path, body in requests:
        response = client.request(method, "/api/v1/" + path, json=body)
        assert response.status_code == 403, (method, path, response.text)


def test_missing_permission(client, sessions, admin):
    with sessions() as db:
        role = db.get(Role, admin.role_id)
        role.permissions = [p for p in role.permissions if p.code != c.USER_VIEW]
        db.commit()
    assert client.get("/api/v1/users").status_code == 403
    assert client.get("/api/v1/roles").status_code == 200


def test_recheck_demoted_actor_after_lock(sessions, admin):
    """Mô phỏng vai trò thay đổi trong session khác để kiểm tra guard đọc lại quyền."""
    with sessions() as db:
        actor = db.get(User, admin.id)
        # Giữ actor trong session đầu, rồi đổi vai trò qua một session khác.
        db.commit()
        with sessions() as other:
            role = other.scalar(select(Role).where(Role.name == "USER"))
            role.permissions = list(other.scalars(select(Permission)))
            other.get(User, admin.id).role = role
            other.commit()
        assert actor.role.name == "ADMIN"
        with pytest.raises(ForbiddenError):
            lock_admin_operation(db, actor, c.ROLE_MANAGE)
