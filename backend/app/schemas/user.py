"""Định nghĩa dữ liệu đầu vào và các dạng phản hồi cho API tài khoản."""
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StrictBool, StringConstraints, field_validator

Username = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: Username
    email: Annotated[EmailStr, Field(max_length=255)] | None = None
    full_name: FullName
    password: str = Field(min_length=8, max_length=128)
    role_id: uuid.UUID


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: Annotated[EmailStr, Field(max_length=255)] | None = None
    full_name: FullName | None = None
    role_id: uuid.UUID | None = None

    @field_validator("full_name", "role_id", mode="before")
    @classmethod
    def not_null(cls, value):
        """Cho phép bỏ qua trường trong PATCH và từ chối null đối với họ tên hoặc vai trò."""
        if value is None:
            raise ValueError("Không được để null")
        return value


class UserStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: StrictBool


class RoleBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str


class UserBasic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    username: str
    email: str | None
    full_name: str | None
    role: RoleBrief


class ProfileOut(UserBasic):
    """Dữ liệu hồ sơ dùng khi đăng nhập và khi xem tài khoản của mình."""
    is_active: bool
    must_change_password: bool


class UserListItem(UserBasic):
    """Dữ liệu của một tài khoản trong danh sách phân trang."""
    is_active: bool
    created_at: datetime


class UserDetail(ProfileOut):
    """Dữ liệu chi tiết tài khoản, gồm các mốc tạo, cập nhật và đăng nhập."""
    created_at: datetime
    updated_at: datetime
    last_login_at: datetime | None


class Pagination(BaseModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int


class UserPage(BaseModel):
    items: list[UserListItem]
    pagination: Pagination
