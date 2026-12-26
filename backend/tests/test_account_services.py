"""Check application decisions without a database or HTTP server."""
from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import create_autospec
from uuid import uuid4

from app.accounts.application import user_service
from app.accounts.constants import ROLE_ADMIN, USER_STATUS_MANAGE
from app.accounts.models import Permission, Role, User
from app.accounts.ports import AccountRepository
from app.core.exceptions import ForbiddenError
from app.core.pagination import PageParams


class AccountServiceTests(TestCase):
    def setUp(self):
        self.repo = create_autospec(AccountRepository, instance=True, spec_set=True)

    def test_partial_last_page(self):
        params = PageParams(page=3, page_size=10)
        user = User(id=uuid4(), username="alice", is_active=True,
                    role=Role(id=uuid4(), name="USER"), created_at=datetime.now(timezone.utc))
        self.repo.search_users.return_value = ([user], 21)
        result = user_service.list_users(self.repo, "ali", None, True, params)
        self.repo.search_users.assert_called_once_with("ali", None, True, params)
        self.assertEqual(result.pagination.total_pages, 3)
        self.assertEqual(result.items[0].username, "alice")

    def test_admin_cannot_disable_self(self):
        role = Role(name=ROLE_ADMIN, permissions=[Permission(code=USER_STATUS_MANAGE)])
        actor = User(id=uuid4(), is_active=True, role=role)
        self.repo.lock_user.return_value = actor
        with self.assertRaises(ForbiddenError):
            user_service.set_status(self.repo, actor, actor.id, False)
        self.repo.lock_admin.assert_called_once_with(actor)
        self.repo.lock_user.assert_called_once_with(actor.id)
        self.repo.revoke_user_tokens.assert_not_called()
        self.repo.commit.assert_not_called()
