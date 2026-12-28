"""Định nghĩa dữ liệu đầu vào và phản hồi cho API vai trò, phân quyền."""
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

RoleName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


class RoleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: RoleName
    description: str | None = None


class RoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: RoleName | None = None
    description: str | None = None

    @field_validator("name", mode="before")
    @classmethod
    def name_not_null(cls, value):
        """Cho phép bỏ qua tên khi cập nhật và từ chối tên được gửi dưới dạng null."""
        if value is None:
            raise ValueError("Không được để null")
        return value


class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    description: str | None
    created_at: datetime


class PermissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    description: str | None


class RolePermissionsUpdate(BaseModel):
    """Chứa toàn bộ ID quyền muốn gán cho vai trò."""
    model_config = ConfigDict(extra="forbid")
    permission_ids: list[uuid.UUID]
