# Tổ chức chức năng và phiên bản API

`/api/v1` là tiền tố URL dành cho phiên bản 1 của hợp đồng API. Thư mục Python được tổ chức theo chức năng để người nhận việc tìm được controller, service và schema ở cùng một nơi.

> [!note] Phạm vi tài liệu
> Đây là cấu trúc đề xuất cho bộ khung trắng. Source Accounts hiện còn router trong `app/accounts/api/v1/`. Ghi chú này minh họa cách bố trí cho bộ khung mới.

## Từ thư mục đến URL

```mermaid
flowchart LR
    M["app/modules/orders/"] --> R["Controller khai báo /orders"]
    R --> A["main.py gắn prefix /api/v1"]
    A --> U["GET /api/v1/orders"]
```

Ví dụ với chức năng đơn hàng.

```text
app/
├── main.py
└── modules/
    └── orders/
        ├── controller.py
        ├── service.py
        ├── repository.py
        └── schema.py
tests/
└── orders/
```

| File | Công việc |
|---|---|
| controller.py | Đọc tham số, kiểm tra quyền và gọi service |
| service.py | Thực hiện quy tắc nghiệp vụ |
| repository.py | Đọc và ghi dữ liệu |
| schema.py | Khai báo cấu trúc đầu vào và đầu ra |
| tests/orders/ | Kiểm tra nghiệp vụ và hành vi API của đơn hàng |

Chỉ tạo những file mà chức năng thực sự cần. Quy tắc phản hồi và phân trang nằm trong [[10 - Phản hồi API và phân trang dùng chung]].

## Ví dụ đăng ký router

Trong `app/modules/orders/controller.py`, khai báo router của chức năng. Route danh sách dùng `PageResponse[OrderOut]` và `params: Paging` theo quy ước Backend.

```python
router = APIRouter(prefix="/orders", tags=["Đơn hàng"])
```

Trong hàm `create_app()`, đăng ký router đó một lần với tiền tố phiên bản.

```python
app.include_router(orders_router, prefix="/api/v1")
```

Khi controller đã khai báo GET cho đường dẫn rỗng, mở `/docs` và tìm `GET /api/v1/orders`. Module khác có thể dùng cùng tiền tố, ví dụ `/api/v1/shipments`, và tự quản lý router của mình.

## Khi nào cần v2?

Thêm chức năng hoặc sửa lỗi vẫn có thể dùng v1 nếu hợp đồng với client giữ tương thích. Ví dụ, đổi kiểu một trường bắt buộc mà giao diện đang đọc có thể cần phiên bản mới. Khi đó đăng ký route v2 cho chức năng bị ảnh hưởng và ghi rõ cách chuyển đổi cho client đang dùng v1.

[Mục lục](01%20-%20Mục%20lục.md) · [Kiến trúc Backend](02%20-%20Kiến%20trúc%20và%20trách%20nhiệm.md)
