# Đặc tả API – Quy ước chung

Tài liệu quy định các tiêu chuẩn áp dụng cho toàn bộ REST API của Backend. Phạm vi chức năng được quản lý tại `SYSTEM_SCOPE.md`; đặc tả từng Endpoint được quản lý trong thư mục `API/`.

## 1. Base Path và phiên bản

- Base Path: `/api/v1`; phiên bản hiện tại: `v1`.
- Base URL được cấu hình theo môi trường, không hardcode trong từng Endpoint.
- Sử dụng URL versioning; thay đổi không tương thích có thể yêu cầu phiên bản mới.

## 2. HTTP Method

| Method | Mục đích |
|---|---|
| GET | Truy xuất dữ liệu, không thay đổi trạng thái hệ thống. |
| POST | Tạo tài nguyên hoặc thực hiện thao tác nghiệp vụ. |
| PUT | Thay thế toàn bộ tài nguyên. |
| PATCH | Cập nhật một phần tài nguyên. |
| DELETE | Xóa tài nguyên khi nghiệp vụ cho phép. |

## 3. Quy ước URL

- Dùng chữ thường, `kebab-case` cho đoạn URL có nhiều từ.
- Ưu tiên danh từ, dùng số nhiều cho tập hợp tài nguyên.
- Dùng Path Parameter để định danh tài nguyên; chỉ lồng tài nguyên khi có quan hệ trực tiếp, tránh lồng quá sâu.
- Dùng Query Parameter để lọc, tìm kiếm, sắp xếp và phân trang.
- Ví dụ: `/api/v1/users`, `/api/v1/users/{user_id}`, `/api/v1/roles/{role_id}/permissions`.

## 4. Request và Validation

- Request Body mặc định sử dụng JSON với `Content-Type: application/json`.
- Tên trường JSON và Query Parameter sử dụng `snake_case`, nhất quán giữa Request và Response khi phù hợp.
- Backend sử dụng Pydantic để kiểm tra kiểu dữ liệu, định dạng, trường bắt buộc và các ràng buộc; không phụ thuộc vào validation của Frontend.
- Request không hợp lệ phải trả về lỗi phù hợp.

## 5. Response

Mọi API sử dụng Response Envelope gồm `success` (Boolean), `message` (mô tả kết quả) và `data` (dữ liệu trả về hoặc `null`). Tên trường sử dụng `snake_case`.

```json
{
  "success": true,
  "message": "Request completed successfully",
  "data": { "id": "..." }
}
```

Thao tác thành công không có dữ liệu trả về sử dụng `200 OK` với `data: null`, không sử dụng `204 No Content`.

## 6. HTTP Status Code

| Status Code | Ý nghĩa |
|---|---|
| 200 OK | Thành công. |
| 201 Created | Tạo tài nguyên thành công. |
| 400 Bad Request | Request không hợp lệ. |
| 401 Unauthorized | Thiếu thông tin xác thực hoặc xác thực không hợp lệ/hết hạn. |
| 403 Forbidden | Đã xác thực nhưng thiếu quyền hoặc bị giới hạn bởi quy tắc nghiệp vụ. |
| 404 Not Found | Không tìm thấy tài nguyên. |
| 409 Conflict | Xung đột dữ liệu hoặc trạng thái tài nguyên. |
| 422 Unprocessable Entity | Dữ liệu không đáp ứng validation. |
| 500 Internal Server Error | Lỗi nội bộ Backend. |

## 7. Phản hồi lỗi

- Sử dụng cùng Response Envelope, đặt `success: false`.
- `message` mô tả lỗi; `data` chứa chi tiết lỗi nếu có, nếu không trả `null`.
- Không tiết lộ thông tin nội bộ nhạy cảm.

```json
{
  "success": false,
  "message": "Validation failed",
  "data": {
    "errors": [{ "field": "username", "message": "This field is required" }]
  }
}
```

## 8. Xác thực và phân quyền

- Sử dụng JWT (HS256) cho Access Token, kết hợp Refresh Token; truyền token qua HttpOnly Cookie bằng header `Set-Cookie`, không trả token gốc trong JSON.
- API xác thực bằng Access Token phải kiểm tra Token hợp lệ, trạng thái tài khoản hiện tại và giới hạn truy cập khi chưa đổi mật khẩu khởi tạo. Login, Logout và Refresh có điều kiện riêng theo `API/ACCOUNT_AUTHORIZATION.md`.
- Sử dụng RBAC: mỗi tài khoản có một Role, mỗi Role có thể có nhiều Permission. Backend truy xuất quyền từ Database, không lưu Role/Permission trong JWT.
- Kiểm tra Permission tương ứng và các giới hạn nghiệp vụ, không chỉ dựa vào tên Role. Kiểm tra quyền sở hữu tài nguyên cá nhân khi cần; không thay thế phân quyền Backend bằng kiểm tra tại Frontend.
- Bảo vệ CSRF cho xác thực bằng Cookie theo chính sách SameSite và kiểm tra Origin tại `API/ACCOUNT_AUTHORIZATION.md`.
- Chi tiết cấu hình Token, Cookie và nghiệp vụ tài khoản được quản lý tại `API/ACCOUNT_AUTHORIZATION.md`.

## 9. Tài liệu API theo nhóm

| Nhóm | Tài liệu | Trạng thái |
|---|---|---|
| A – Quản lý tài khoản và phân quyền | [ACCOUNT_AUTHORIZATION.md](API/ACCOUNT_AUTHORIZATION.md) | Đã chốt thiết kế chính; còn chi tiết triển khai và schema. |
| B – Dashboard tổng quan giao nhận | Chưa tạo | Chưa hoàn thiện đặc tả. |
| C – Phân tích hoạt động giao nhận | Chưa tạo | Chưa hoàn thiện đặc tả. |
| F – Hỗ trợ hệ thống | Chưa tạo | Chưa hoàn thiện đặc tả. |

Các nhóm khác chỉ được bổ sung khi phạm vi được thống nhất. Không lặp lại quy ước chung trong từng tài liệu API.
