import pytest
from sqlalchemy import select

from app.accounts.features.roles.crud import RoleCrud, roles
from app.accounts.features.users.crud import users
from app.accounts.models import Role, User


def test_role_policy(session_factory):
    assert roles is RoleCrud()
    assert roles is not users
    with session_factory() as session:
        default = session.scalar(select(Role).where(Role.name == "ADMIN"))
        assert default is not None
        with pytest.raises(ValueError):
            roles.delete(session, default)
        with pytest.raises(ValueError):
            roles.update(session, default, {"name": "OTHER"})
        with pytest.raises(ValueError):
            roles.update(session, default, {"permissions": []})
        with pytest.raises(ValueError):
            roles.create(session, User())


def test_role_lifecycle(admin):
    response = admin.post("/api/v1/roles", json={"name": "REPORTER"})
    assert response.status_code == 201
    url = "/api/v1/roles/" + response.json()["data"]["id"]
    assert admin.patch(url, json={"description": "Report viewer"}).status_code == 200
    assert admin.get(url).json()["data"]["description"] == "Report viewer"
    assert admin.delete(url).status_code == 200
    assert admin.get(url).status_code == 404
