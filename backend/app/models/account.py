"""Model ánh xạ các bảng đã tạo bằng SQL (SQL-first)."""
import uuid
from datetime import datetime

from sqlalchemy import CHAR, Column, DateTime, ForeignKey, Index, String, Table, Text, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def uuid_pk() -> Mapped[uuid.UUID]:
    """Khai báo khóa chính UUID với giá trị mặc định do database sinh."""
    return mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))


def created_col() -> Mapped[datetime]:
    """Khai báo cột thời điểm tạo có múi giờ và mặc định lấy giờ từ database."""
    return mapped_column(DateTime(timezone=True), server_default=func.now())


# Bảng trung gian cho quan hệ nhiều-nhiều giữa vai trò và quyền.
role_permissions = Table(
    "role_permissions",
    Base.metadata,
    Column("role_id", ForeignKey("roles.id"), primary_key=True),
    Column("permission_id", ForeignKey("permissions.id"), primary_key=True),
)


class Permission(Base):
    __tablename__ = "permissions"
    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(Text)


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(50), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_col()
    permissions: Mapped[list[Permission]] = relationship(secondary=role_permissions, order_by=Permission.code)


class User(Base):
    """Lưu thông tin tài khoản, vai trò và trạng thái đăng nhập."""
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = uuid_pk()
    username: Mapped[str] = mapped_column(String(100), unique=True)
    email: Mapped[str | None] = mapped_column(String(255))
    password_hash: Mapped[str] = mapped_column(Text)
    full_name: Mapped[str | None] = mapped_column(String(255))
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id"))
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    must_change_password: Mapped[bool] = mapped_column(server_default=text("true"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_col()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # selectin: truy vấn riêng, không xung đột với SELECT ... FOR UPDATE
    role: Mapped[Role] = relationship(lazy="selectin")


class RefreshToken(Base):
    """Lưu bản băm refresh token và các mốc hết hạn, sử dụng, thu hồi."""
    __tablename__ = "refresh_tokens"
    # Index duy nhất chỉ áp dụng cho token chưa thu hồi, kể cả token đã hết hạn.
    __table_args__ = (
        Index(
            "uq_refresh_tokens_active_user", "user_id", unique=True,
            postgresql_where=text("revoked_at IS NULL"),
            sqlite_where=text("revoked_at IS NULL"),
        ),
        Index("idx_refresh_tokens_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[str] = mapped_column(CHAR(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_col()
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
