import pytest
from sqlalchemy import select

from app.accounts.features.users.crud import UserCrud, users
from app.accounts.models import User


def test_user_fields_and_session_isolation(session_factory):
    assert users is UserCrud()
    assert not hasattr(users, "delete")
    with session_factory() as first, session_factory() as second:
        admin = first.scalar(select(User).where(User.username == "admin"))
        original = admin.full_name
        with pytest.raises(AttributeError):
            users.session = first
        with pytest.raises(ValueError):
            users.update(second, admin, {"full_name": "Other"})
        with pytest.raises(ValueError):
            users.update(first, admin, {"full_name": "Other", "is_active": False})
        assert admin.full_name == original
        users.update(first, admin, {"full_name": "Updated"})
        first.flush()
        assert users.get(second, admin.id).full_name == original
        first.rollback()
        assert admin.full_name == original


def test_user_update_via_api(admin):
    response = admin.get("/api/v1/users/me")
    user_id = response.json()["data"]["id"]
    url = f"/api/v1/users/{user_id}"
    assert admin.patch(url, json={"is_active": False}).status_code == 422
    assert admin.patch(url, json={"full_name": "New Name"}).status_code == 200
    assert admin.get(url).json()["data"]["full_name"] == "New Name"
