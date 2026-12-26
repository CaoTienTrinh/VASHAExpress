# Tài khoản và phân quyền

## 1. Phạm vi

| Nhóm | Chức năng                             | Trạng thái   |
| ---- | ------------------------------------- | ------------ |
| A    | BE-01 đến BE-11, làm mới Access Token | Đã viết code |

## 2. Công nghệ

Python 3.12, FastAPI, Uvicorn, PostgreSQL 13+, SQLAlchemy, psycopg, Pydantic, PyJWT, Argon2, pytest, httpx.
Không dùng Alembic vì project theo hướng SQL-first.

## 3. Kiến trúc và mã nguồn

Backend tổ chức theo nghiệp vụ. Module `app/accounts` quản lý tài khoản, còn `app/analytics` truy vấn báo cáo của DE. Cả hai nhận đối tượng thực thi qua Dependency Injection. Với tài khoản, FastAPI dùng lại cùng repository trong một request để xác thực và xử lý nghiệp vụ trên cùng phiên PostgreSQL.

```mermaid
flowchart TD
    R["accounts/api · Router"] --> A["accounts/application · Service và Guards"]
    A --> P["ports.py · AccountRepository"]
    D["api/deps.py · Dependency Injection"] --> I["repository.py · SqlAccountRepository"]
    I -. "triển khai" .-> P
    I --> S["persistence/session.py · SQLAlchemy Session"]
    S --> DB[("PostgreSQL")]
    SQL["database/scripts · DDL"] --> Init["scripts/apply_schema.py"]
    Init --> DB
    Seed["scripts/seed_accounts.py"] --> S
```

| Cần thay đổi | Đọc hoặc sửa ở đâu |
|---|---|
| Tạo bảng và ràng buộc | `database/scripts/` chứa DDL. Chạy bằng `scripts/apply_schema.py`. Lệnh CREATE TABLE IF NOT EXISTS không tự sửa bảng đã tồn tại. |
| Khởi tạo vai trò, quyền và Admin | `scripts/seed_accounts.py` chạy chủ động sau khi tạo bảng. |
| Cấu hình kết nối và đóng phiên | `app/persistence/session.py` cung cấp một Session cho mỗi request. |
| Ánh xạ bảng thành đối tượng Python | `app/accounts/models/` mô tả năm bảng tài khoản. Hai bảng đơn hàng chỉ có trong SQL. |
| Thêm truy vấn, phân trang hoặc khóa dòng | Khai báo phương thức ở `accounts/ports.py` và triển khai ở `accounts/repository.py`. |
| Đổi quy tắc cấp quyền, đăng nhập, bảo vệ Admin | `app/accounts/application/` quyết định khi nào ghi nhận transaction. |
| Đổi API hoặc cấu trúc JSON | `app/accounts/api/` và `app/accounts/schemas/`. |
| Đổi quy tắc token và mật khẩu | `app/accounts/security.py` và `app/accounts/constants.py`. |
| Thay đổi cấu hình chung, lỗi, log, middleware | `app/core/` và `app/main.py`. |

**Ví dụ vô hiệu hóa tài khoản.** Router xác thực người thao tác. Service yêu cầu repository khóa thao tác quản trị và tải lại quyền. Sau khi kiểm tra quyền, service khóa dòng tài khoản đích, ngăn tự khóa và bảo vệ Admin cuối cùng. Thu hồi refresh token và cập nhật trạng thái cùng nằm trong một transaction. Nếu có lỗi trước commit, việc đóng phiên sẽ hủy phần chưa ghi nhận.

Module dùng Repository và Service Layer. Các service vẫn dùng đối tượng ORM và DTO Pydantic, nên việc thay hoàn toàn ORM cũng cần điều chỉnh mô hình. Có thể chạy `python -m unittest discover -s tests -p test_account_services.py` để thử quy tắc nghiệp vụ với repository giả lập mà không cần máy chủ PostgreSQL.

## 4. Chạy trên Ubuntu

Chạy từ thư mục backend với một database PostgreSQL đã tạo và tài khoản có quyền tạo bảng. Điền `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USERNAME` và `DB_PASSWORD` theo PostgreSQL đang dùng. Backend tự ghép URL và xử lý ký tự đặc biệt trong mật khẩu. Nếu có `DATABASE_URL` cũ, giá trị này được ưu tiên. Bỏ biến đó khi dùng cấu hình tách trường.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp -n .env.example .env
chmod 600 .env
```

Điền thông tin PostgreSQL, JWT_SECRET và SEED_ADMIN_PASSWORD vào .env. Dùng khóa JWT ngẫu nhiên riêng, khác khóa DE. Chỉ chạy hai lệnh đầu dưới đây khi đã kiểm tra đúng database đích. Chúng tạo bảng và ghi dữ liệu khởi tạo.

```bash
python -m scripts.apply_schema
python -m scripts.seed_accounts
```

Sau khi tạo Admin thành công, xóa SEED_ADMIN_PASSWORD khỏi .env. Khởi động bằng factory của dự án.

```bash
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Nếu Docker đang dùng cổng 8000, chọn cổng trống và bổ sung địa chỉ tương ứng vào ALLOWED_ORIGINS. Khi chỉ chạy tài khoản, dùng /api/v1/health để kiểm tra PostgreSQL. Khi chạy đồng thời hai nhóm, /health kiểm tra tiến trình và /api/v1/health kiểm tra database.

### Chạy cùng Analytics bằng Docker

Compose nạp .env.analytics và tùy chọn .env. Với PostgreSQL trên máy Ubuntu, đặt `DB_DOCKER_HOST=host.docker.internal`. Compose dùng giá trị này làm DB_HOST bên trong container. PostgreSQL phải cho phép kết nối từ mạng Docker tương ứng. Nếu PostgreSQL chỉ lắng nghe loopback, có thể chạy Backend trực tiếp trên máy thay vì thay đổi quyền truy cập database.

```bash
docker compose up -d --build --wait
curl -i http://127.0.0.1:8000/api/v1/health
```

Không có cấu hình tài khoản thì Compose vẫn phục vụ 8 API Analytics. Khi bật tài khoản, các route Analytics hiện vẫn giữ chính sách truy cập cũ. Đăng nhập tài khoản không tự giới hạn quyền đọc Analytics.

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

Phản hồi của nhóm tài khoản có dạng `{"success": bool, "message": str, "data": ...}`.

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

Dùng PostgreSQL riêng dành cho kiểm thử với tên database kết thúc bằng `_test`. Đặt TEST_DATABASE_URL trong môi trường trước khi chạy `python -m pytest tests/accounts -v`. Mỗi test tạo một schema có tên ngẫu nhiên và dọn schema đó khi kết thúc. Nếu không có URL, bộ test tài khoản được bỏ qua.

[Mục lục](01%20-%20Mục%20lục.md)
