from collections.abc import Mapping

from sqlalchemy.orm import Session

from app.accounts.constants import DEFAULT_ROLES
from app.accounts.models import Role
from app.persistence.crud import DeletableCrud


class RoleCrud(DeletableCrud[Role]):
    __slots__ = ()
    model = Role
    writable = frozenset({"name", "description"})

    def update(self, session: Session, entity: Role, changes: Mapping[str, object]) -> None:
        if entity.name in DEFAULT_ROLES and changes.get("name", entity.name) != entity.name:
            raise ValueError("Cannot rename a default role")
        super().update(session, entity, changes)

    def before_delete(self, session: Session, entity: Role) -> None:
        if entity.name in DEFAULT_ROLES:
            raise ValueError("Cannot delete a default role")
        entity.permissions.clear()
        session.flush()


roles = RoleCrud()
