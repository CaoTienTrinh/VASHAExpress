"""Dùng chung giới hạn truy vấn và thông tin phản hồi cho phân trang theo số trang."""
from typing import Generic, Self, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class PageParams(BaseModel):
    model_config = ConfigDict(frozen=True)

    page: int = Field(1, ge=1, le=1_000_000)
    page_size: int = Field(20, ge=1, le=100)

    @property
    def offset(self) -> int:
        """Đổi số trang bắt đầu từ 1 thành số dòng cần bỏ qua."""
        return (self.page - 1) * self.page_size


class Pagination(PageParams):
    total_items: int = Field(ge=0)
    total_pages: int = Field(ge=0)


class Page(BaseModel, Generic[T]):
    items: list[T]
    pagination: Pagination

    @classmethod
    def from_results(cls, items: list, total: int, params: PageParams) -> Self:
        """Tạo phản hồi phân trang từ dữ liệu một trang và tổng số bản ghi."""
        if len(items) > params.page_size:
            raise ValueError("Repository returned more than one page")
        size = params.page_size
        metadata = Pagination(
            page=params.page,
            page_size=size,
            total_items=total,
            total_pages=(total + size - 1) // size,
        )
        return cls(items=items, pagination=metadata)
