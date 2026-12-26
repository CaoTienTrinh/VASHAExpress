"""Paginate a filtered SQLAlchemy select returning one entity per row."""
from typing import TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.pagination import PageParams

T = TypeVar("T")


def paginate(session: Session, query: Select[tuple[T]], params: PageParams) -> tuple[list[T], int]:
    """Supply an unsliced query ordered by a stable key including a unique tie-breaker."""
    count_query = select(func.count()).select_from(query.order_by(None).subquery())
    total = session.scalar(count_query) or 0
    if params.offset >= total:
        return [], total
    rows = session.scalars(query.offset(params.offset).limit(params.page_size))
    return list(rows), total
