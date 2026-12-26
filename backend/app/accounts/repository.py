"""PostgreSQL queries and locking for the account module."""
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from .constants import ADMIN_LOCK_KEY, ROLE_ADMIN
from .models import Permission, RefreshToken, Role, User


class SqlAccountRepository:
    def __init__(self, session: Session):
        self.session = session

    def user(self, user_id: UUID) -> User | None:
        return self.session.get(User, user_id)

    def _lock_user(self, condition) -> User | None:
        # FOR NO KEY UPDATE serializes login, disable and password changes.
        stmt = (select(User).where(condition).with_for_update(key_share=True)
                .execution_options(populate_existing=True))
        return self.session.scalar(stmt)

    def lock_user(self, user_id: UUID) -> User | None:
        return self._lock_user(User.id == user_id)

    def lock_login(self, username: str) -> User | None:
        return self._lock_user(User.username == username)

    def username_exists(self, username: str) -> bool:
        return self.session.scalar(select(User.id).where(User.username == username)) is not None

    def search_users(self, search: str | None, role_id: UUID | None,
                     is_active: bool | None, page: int, page_size: int) -> tuple[list[User], int]:
        conditions = []
        if search:
            conditions.append(or_(
                User.username.icontains(search, autoescape=True),
                User.full_name.icontains(search, autoescape=True),
            ))
        if role_id is not None:
            conditions.append(User.role_id == role_id)
        if is_active is not None:
            conditions.append(User.is_active.is_(is_active))
        total = self.session.scalar(select(func.count(User.id)).where(*conditions)) or 0
        stmt = (select(User).where(*conditions)
                .order_by(User.created_at.desc(), User.id.desc())
                .offset((page - 1) * page_size).limit(page_size))
        return list(self.session.scalars(stmt)), total

    def lock_admin(self, actor: User) -> None:
        self.session.execute(select(func.pg_advisory_xact_lock(ADMIN_LOCK_KEY)))
        self.session.refresh(actor)
        self.session.refresh(actor.role)
        self.session.refresh(actor.role, ["permissions"])

    def other_active_admins(self, user_id: UUID) -> int:
        stmt = (select(func.count(User.id)).join(Role, User.role_id == Role.id)
                .where(Role.name == ROLE_ADMIN, User.is_active.is_(True), User.id != user_id))
        return self.session.scalar(stmt) or 0

    def role(self, role_id: UUID) -> Role | None:
        return self.session.get(Role, role_id)

    def roles(self) -> list[Role]:
        return list(self.session.scalars(select(Role).order_by(Role.name)))

    def role_name_exists(self, name: str, exclude_id: UUID | None) -> bool:
        stmt = select(Role.id).where(func.lower(Role.name) == name.lower())
        if exclude_id is not None:
            stmt = stmt.where(Role.id != exclude_id)
        return self.session.scalar(stmt) is not None

    def role_in_use(self, role_id: UUID) -> bool:
        return self.session.scalar(select(User.id).where(User.role_id == role_id).limit(1)) is not None

    def permissions(self, ids: set[UUID] | None = None) -> list[Permission]:
        stmt = select(Permission).order_by(Permission.code)
        if ids is not None:
            stmt = stmt.where(Permission.id.in_(ids))
        return list(self.session.scalars(stmt))

    def refresh_token(self, digest: str) -> RefreshToken | None:
        return self.session.scalar(select(RefreshToken).where(RefreshToken.token_hash == digest))

    def _revoke(self, condition, now: datetime) -> None:
        self.session.execute(update(RefreshToken)
                             .where(condition, RefreshToken.revoked_at.is_(None))
                             .values(revoked_at=now))

    def revoke_user_tokens(self, user_id: UUID, now: datetime) -> None:
        self._revoke(RefreshToken.user_id == user_id, now)

    def revoke_token(self, digest: str, now: datetime) -> None:
        self._revoke(RefreshToken.token_hash == digest, now)

    def add(self, entity: User | Role | RefreshToken) -> None:
        self.session.add(entity)

    def refresh(self, entity: User | Role, fields: list[str] | None = None) -> None:
        self.session.refresh(entity, fields)

    def delete_role(self, role: Role) -> None:
        role.permissions.clear()
        self.session.flush()
        self.session.delete(role)

    def commit(self) -> None:
        self.session.commit()
