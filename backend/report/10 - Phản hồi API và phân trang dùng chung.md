# Phản hồi API và phân trang dùng chung

## 1. Chọn kiểu trả về cho controller

Trong dự án này, hàm gắn với FastAPI Router đóng vai trò controller. Khai báo kiểu trả về ở `response_model` để FastAPI kiểm tra dữ liệu và sinh tài liệu Swagger.

| Nhu cầu | Kiểu phản hồi | Ví dụ |
|---|---|---|
| Một đối tượng | `ApiResponse[UserDetail]` | Đọc hồ sơ theo ID |
| Không có dữ liệu trả về | `ApiResponse[None]` | Đăng xuất |
| Danh sách ngắn không chia trang | `ApiResponse[list[RoleOut]]` | Danh sách vai trò hiện có |
| Danh sách chia trang | `PageResponse[UserListItem]` | Tìm kiếm tài khoản |
| Báo cáo Analytics | `DataResponse[Regions]` | BE-19 giữ cấu trúc chỉ có data |

[responses.py](../app/core/responses.py) cung cấp `ok()`, `error_response()`, các kiểu phản hồi và dependency `Paging`. Controller trả kết quả thành công bằng `ok()`. Với lỗi nghiệp vụ, service phát sinh ngoại lệ để [bộ xử lý lỗi](../app/core/errors.py) quyết định mã HTTP. Không trả HTTP 200 kèm thông báo lỗi.

## 2. Luồng lấy một trang

```mermaid
sequenceDiagram
    participant C as Controller
    participant S as Service
    participant R as Repository
    participant P as PostgreSQL
    C->>C: Kiểm tra quyền và tham số Paging
    C->>S: list_users với bộ lọc và PageParams
    S->>R: search_users
    R->>P: COUNT trên truy vấn đã lọc
    P-->>R: Tổng số dòng
    alt Trang còn dữ liệu
        R->>P: ORDER BY rồi OFFSET và LIMIT
        P-->>R: Các dòng thuộc trang
    else Trang vượt phạm vi
        R->>R: Trả danh sách rỗng
    end
    R-->>S: items và total
    S->>S: Page.from_results chuyển ORM sang DTO
    S-->>C: Page gồm items và pagination
    C-->>C: ok và PageResponse kiểm tra đầu ra
```

| Tham số | Mặc định | Giới hạn |
|---|---|---|
| page | 1 | 1 đến 1.000.000 |
| page_size | 20 | 1 đến 100 |

Với 21 tài khoản phù hợp và 10 dòng mỗi trang, trang 3 bỏ qua 20 dòng và trả 1 dòng. Trang 4 trả HTTP 200 với `items: []` và vẫn giữ tổng 21. Nếu không có kết quả, cả total_items và total_pages đều bằng 0. Giá trị ngoài giới hạn đầu vào trả 422.

## 3. Triển khai một controller mới

### Bước 1 · Repository

Tạo truy vấn có bộ lọc trước khi gọi [paginate](../app/persistence/pagination.py). Chỉ truyền truy vấn chưa áp dụng LIMIT hoặc OFFSET. Mỗi dòng phải đại diện cho một đối tượng. Khi join bảng một-nhiều, cần loại trùng phù hợp trước khi phân trang.

```python
from sqlalchemy import select
from app.persistence.pagination import paginate

query = select(User).where(*conditions).order_by(User.created_at.desc(), User.id.desc())
return paginate(self.session, query, params)
```

ID là tiêu chí phụ để thứ tự ổn định khi nhiều bản ghi cùng thời điểm tạo. Nếu dữ liệu thay đổi giữa hai lần gọi, phân trang theo offset vẫn có thể dịch chuyển. Phải áp dụng điều kiện giới hạn quyền truy cập trước khi đếm để không lộ tổng của các bản ghi ngoài phạm vi.

### Bước 2 · Service

```python
from app.core.pagination import Page, PageParams

items, total = repo.search_users(search, role_id, is_active, params)
return Page[UserListItem].from_results(items, total, params)
```

[PageParams và Page](../app/core/pagination.py) quản lý offset, giới hạn và tổng số trang. DTO đọc từ ORM cần hỗ trợ `from_attributes=True`. Chỉ khai báo những trường mà người dùng được phép thấy. Không truyền trực tiếp thuộc tính nội bộ của ORM vào JSON.

### Bước 3 · Controller

Ví dụ rút gọn từ [users.py](../app/accounts/api/v1/users.py). Dùng mẫu này khi tạo tuyến mới, tránh đăng ký trùng endpoint hiện có.

```python
from app.core.responses import PageResponse, Paging, ok

@router.get("", response_model=PageResponse[UserListItem],
            dependencies=[Depends(require_permission(c.USER_VIEW))])
def list_users(repo: Accounts, params: Paging):
    page = user_service.list_users(repo, None, None, None, params)
    return ok(page)
```

`Paging` cung cấp hai query parameter trong Swagger. Hàm thực tế còn nhận search, role_id và is_active. Không tự tính lại offset trong controller. Khi tạo đối tượng, khai báo HTTP 201 trên decorator. Khi không có nội dung nghiệp vụ, dùng `ok(message="Thành công")` với data bằng null.

## 4. Demo với Swagger

1. Bật module Accounts và kiểm tra PostgreSQL theo [[08 - Tài khoản và phân quyền]].
2. Mở [Swagger](http://127.0.0.1:8000/docs), đăng nhập bằng tài khoản đã đổi mật khẩu và có quyền xem người dùng.
3. Chọn GET /api/v1/users, nhấn **Try it out**. Đặt page=1, page_size=2. Ghi nhận total_items và ID trong items.
4. Đổi page=2, giữ nguyên bộ lọc. Nếu dữ liệu không đổi, tổng phải giữ nguyên và ID không trùng trang đầu.
5. Nhập search không khớp để xem trang rỗng. Thử page_size=101 để xem lỗi xác thực đầu vào.

Ví dụ phản hồi khi không tìm thấy người dùng với kích thước trang 2.

```json
{
  "success": true,
  "message": "Thành công",
  "data": {
    "items": [],
    "pagination": {"page": 1, "page_size": 2, "total_items": 0, "total_pages": 0}
  }
}
```

Giao diện có thể bật nút trang trước khi `page > 1` và trang sau khi `page < total_pages`. Đặt lại page về 1 mỗi lần đổi bộ lọc hoặc kích thước trang.

## 5. Kiểm thử

Chạy từ backend. Lệnh thứ hai cần TEST_DATABASE_URL trỏ tới PostgreSQL riêng có tên kết thúc bằng _test. Không sử dụng database thật.

```bash
python -m pytest tests/test_pagination.py -v
python -m pytest tests/accounts/users/test_user_pages.py -v
```

[Unit test](../tests/test_pagination.py) kiểm tra mặc định, làm tròn, giới hạn và lỗi. [Integration test](../tests/accounts/users/test_user_pages.py) kiểm tra hai trang liên tiếp, bộ lọc, trang vượt giới hạn và trường nhạy cảm.

> [!note] Phạm vi áp dụng
> Chỉ GET /api/v1/users đang dùng PageResponse. Không tự thêm page cho các báo cáo DE đang dùng limit hoặc top_regions. Muốn phân trang chính xác, DE cần cung cấp tổng số kết quả phù hợp và cách truy vấn từng trang.

[Mục lục](01%20-%20Mục%20lục.md) · [CRUD dùng chung](09%20-%20CRUD%20dùng%20chung%20và%20phân%20công%20chức%20năng.md)

## 6. Kiểm tra controller tự động

Khi gọi `create_app()`, Backend duyệt các route FastAPI đã đăng ký trong cấu hình hiện tại. Nếu có lỗi, Backend dừng khởi tạo và in tất cả vị trí cần sửa. Lệnh sau kiểm tra cả hai module trong tiến trình thử riêng, không cần kết nối PostgreSQL thật.

```bash
python -m pytest tests/test_controller_checks.py -q
```

| Mã | Nguyên nhân | Cách sửa |
|---|---|---|
| API001 | Chưa có lớp phản hồi chung | Khai báo `response_model=ApiResponse[ItemOut]` hoặc `PageResponse[ItemOut]` |
| API002 | Danh sách thiếu kiểu trang | Dùng `response_model=PageResponse[ItemOut]` |
| API003 | Thiếu dependency hoặc khai báo page riêng | Dùng `params: Paging` và truyền params xuống service |

Quy ước đặt tên GET danh sách là `list_...` hoặc `search_...`. Kiểm tra cũng nhận diện kiểu mảng, Page và tham số page, page_size. Một controller trả đối tượng tùy ý có mảng lồng bên trong và không theo quy ước tên cần được review thủ công. Kiểm tra không xác nhận câu SQL có sử dụng LIMIT hay không.

Giữ hợp đồng hiện có cho health ở gốc, tám báo cáo DE và ba danh sách tra cứu vai trò, quyền. Các ngoại lệ nằm trong [controller_checks.py](../app/core/controller_checks.py). Route chi tiết và thao tác ghi thông thường chỉ cần ApiResponse. Khi thêm route, dùng [bài kiểm thử controller](../tests/test_controller_checks.py) để đối chiếu ví dụ đúng và sai.
