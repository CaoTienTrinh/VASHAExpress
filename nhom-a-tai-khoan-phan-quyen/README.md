# TÀI LIỆU TRIỂN KHAI BACKEND

## 1. Phạm vi

| Nhóm | Chức năng                             | Trạng thái   |
| ---- | ------------------------------------- | ------------ |
| A    | BE-01 đến BE-11, làm mới Access Token | Đã viết code |

## 2. Công nghệ

Python 3.11+, FastAPI, Uvicorn, PostgreSQL 13+, SQLAlchemy, psycopg, Pydantic, PyJWT, Argon2, pytest, httpx.
Không dùng Alembic vì project theo hướng SQL-first.

## 3. Kiến trúc và mã nguồn

`Router → Dependencies/Schema → Service → Model → PostgreSQL`

| Đường dẫn                 | Vai trò                                                             |
| ------------------------- | ------------------------------------------------------------------- |
| `app/main.py`             | Khởi tạo ứng dụng                                                   |
| `app/core/`               | Cấu hình, hằng số, bảo mật, response, lỗi, middleware, log          |
| `app/db/`                 | Kết nối database, seed (`seed.py`)                                  |
| `app/models/`             | Model của 5 bảng nhóm A                                             |
| `app/schemas/`            | Kiểm tra dữ liệu vào, định dạng dữ liệu ra                          |
| `app/services/`           | Nghiệp vụ: `auth_service`, `user_service`, `role_service`, `guards` |
| `app/api/`                | Router, xác thực, phân quyền (`deps.py`), cookie                    |
| `database/scripts/`       | 2 file SQL tạo bảng                                                 |
| `database/seeds/`         | Để trống: seed viết bằng Python vì cần hash Argon2                  |
| `scripts/apply_schema.py` | Chạy các file SQL                                                   |
| `tests/`                  | Kiểm thử tích hợp                                                   |

## 4. Cài đặt và chạy (Windows PowerShell)

1. Tạo database: `createdb -U postgres logistics` (hoặc tạo bằng pgAdmin).
2. Cài môi trường:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

3. Điền `.env`: mật khẩu PostgreSQL, `JWT_SECRET` (từ 32 ký tự), `SEED_ADMIN_PASSWORD` (8-128 ký tự).
4. Khởi tạo và chạy:

```powershell
python -m scripts.apply_schema
python -m app.db.seed
uvicorn app.main:app --reload
```

5. Mở http://127.0.0.1:8000/docs

Trên Linux/macOS thay lệnh kích hoạt bằng `source .venv/bin/activate` và dùng `cp`.

## 5. Luồng sử dụng lần đầu

1. `POST /auth/login` bằng tài khoản Admin đã seed.
2. `PATCH /users/me/password` để đổi mật khẩu khởi tạo (cookie bị xóa).
3. Đăng nhập lại, sau đó dùng các API quản trị.

## 6. Danh sách API (tiền tố `/api/v1`)

| Method             | Endpoint                       | Yêu cầu                 |
| ------------------ | ------------------------------ | ----------------------- |
| POST               | `/auth/login`                  | Không                   |
| POST               | `/auth/logout`                 | Refresh cookie (nếu có) |
| POST               | `/auth/refresh`                | Refresh cookie          |
| GET                | `/users/me`                    | Đăng nhập               |
| PATCH              | `/users/me/password`           | Đăng nhập               |
| POST               | `/users`                       | `user.create`           |
| GET                | `/users`, `/users/{user_id}`   | `user.view`             |
| PATCH              | `/users/{user_id}`             | `user.update`           |
| PATCH              | `/users/{user_id}/status`      | `user.status.manage`    |
| GET, POST          | `/roles`                       | `role.manage`           |
| GET, PATCH, DELETE | `/roles/{role_id}`             | `role.manage`           |
| GET                | `/permissions`                 | `permission.manage`     |
| GET, PUT           | `/roles/{role_id}/permissions` | `permission.manage`     |
| GET                | `/health`                      | Không                   |

## 7. Quy ước response và lỗi

Mọi response có dạng `{"success": bool, "message": str, "data": ...}`.

| Mã  | Trường hợp                                                                        |
| --- | --------------------------------------------------------------------------------- |
| 400 | JSON sai, sai mật khẩu hiện tại, mật khẩu mới trùng cũ, không có gì để cập nhật   |
| 401 | Chưa đăng nhập, token sai/hết hạn, tài khoản bị khóa, đăng nhập sai               |
| 403 | Thiếu quyền, chưa đổi mật khẩu khởi tạo, tự khóa/tự hạ quyền, Origin không hợp lệ |
| 404 | Không tìm thấy tài nguyên                                                         |
| 409 | Trùng username/tên vai trò, vi phạm quy tắc bảo vệ Admin hoặc vai trò             |
| 422 | Dữ liệu không qua validation                                                      |
| 500 | Lỗi nội bộ (chi tiết chỉ ghi trong log)                                           |
| 503 | Health check không kết nối được database                                          |

## 8. Bảo mật

- Access Token: JWT HS256, 30 phút. Refresh Token: ngẫu nhiên, 7 ngày, chỉ lưu SHA-256, không rotation.
- Cookie HttpOnly, SameSite=Lax, Path=/. Đặt `COOKIE_SECURE=true` khi chạy HTTPS.
- CSRF: mọi request POST/PUT/PATCH/DELETE phải có `Origin` nằm trong `ALLOWED_ORIGINS`. Khi dùng Postman hoặc curl phải tự thêm header này.
- Frontend phải gửi kèm cookie (`credentials: "include"` hoặc `withCredentials: true`), và nên cùng site với Backend do SameSite=Lax (ví dụ không trộn `localhost` với `127.0.0.1`).
- Thao tác quản trị được tuần tự hóa bằng advisory lock của PostgreSQL, tránh trường hợp hai Admin khóa nhau cùng lúc.

## 9. Kiểm thử

Tạo một database **riêng** (test sẽ xóa sạch bảng tài khoản):

```powershell
createdb -U postgres logistics_test
$env:TEST_DATABASE_URL="postgresql+psycopg://postgres:PASSWORD@localhost:5432/logistics_test"
pytest -v
```
