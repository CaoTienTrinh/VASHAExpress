"""Stateless CRUD operations. The caller owns the session and transaction."""
from abc import ABC, abstractmethod
from collections.abc import Mapping
from threading import Lock
from typing import ClassVar, Generic, Self, TypeVar
from uuid import UUID

from sqlalchemy import inspect
from sqlalchemy.orm import Session

Entity = TypeVar("Entity")


class BaseCrud(ABC, Generic[Entity]):
    __slots__ = ()
    writable: ClassVar[frozenset[str]] = frozenset()

    _lock = Lock()

    def __new__(cls) -> Self:
        # Look up on the concrete class so different models never share an instance.
        with cls._lock:
            if "_instance" not in cls.__dict__:
                cls._instance = super().__new__(cls)
            return cls._instance

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if cls.__dict__.get("__slots__") != () or "__init__" in cls.__dict__:
            raise TypeError("CRUD singletons must have empty slots and no initializer")

    @property
    @abstractmethod
    def model(self) -> type[Entity]: ...

    def create(self, session: Session, entity: Entity) -> None:
        if type(entity) is not self.model or not inspect(entity).transient:
            raise ValueError("Expected a new entity of the configured model")
        session.add(entity)

    def get(self, session: Session, entity_id: UUID) -> Entity | None:
        return session.get(self.model, entity_id)

    def _check_persistent(self, session: Session, entity: Entity) -> None:
        if type(entity) is not self.model or entity not in session or not inspect(entity).persistent:
            raise ValueError("Expected a persistent entity in the current session")

    def update(self, session: Session, entity: Entity, changes: Mapping[str, object]) -> None:
        self._check_persistent(session, entity)
        if not changes or not changes.keys() <= self.writable:
            raise ValueError("Empty update or field outside the allowlist")
        for field, value in changes.items():
            setattr(entity, field, value)


class DeletableCrud(BaseCrud[Entity]):
    """Opt in only for entities whose business rules permit physical deletion."""
    __slots__ = ()

    def delete(self, session: Session, entity: Entity) -> None:
        self._check_persistent(session, entity)
        self.before_delete(session, entity)
        session.delete(entity)

    @abstractmethod
    def before_delete(self, session: Session, entity: Entity) -> None: ...
