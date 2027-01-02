# BACKEND_CONTEXT.md

## 1. Backend Overview

Backend chịu trách nhiệm xây dựng phần xử lý phía server, cung cấp RESTful API và kết nối các thành phần của hệ thống.

Các nhiệm vụ chính:
- Xử lý nghiệp vụ phía server.
- Truy xuất và quản lý dữ liệu.
- Xác thực người dùng và phân quyền.
- Cung cấp dữ liệu cho Frontend.
- Tích hợp với Data Engineer và thành phần Machine Learning.

## 2. Backend Architecture

Backend định hướng tổ chức theo mô hình phân lớp trong một ứng dụng:

- **API Layer:** Tiếp nhận request, validation và trả response.
- **Business Logic Layer:** Xử lý nghiệp vụ và điều phối các thành phần.
- **Data Access Layer:** Truy vấn và thao tác với database.
- **Integration Layer:** Giao tiếp với các thành phần dữ liệu và ML bên ngoài.

Docker Compose chạy các lớp này trong cùng ứng dụng FastAPI. Các tác vụ migration, seed và nạp CSV chạy riêng khi khởi tạo.

## 3. Backend Responsibilities

Backend phụ trách:
- Phát triển và duy trì RESTful API.
- Triển khai nghiệp vụ phía server theo phạm vi hệ thống.
- Quản lý truy cập và phân quyền.
- Khởi tạo Operational, nạp CSV LaDe và cung cấp tài khoản đọc dữ liệu cho DE.
- Truy xuất, cung cấp dữ liệu phục vụ phân tích hoạt động giao nhận (Logistics Analytics) để Frontend hiển thị trên Dashboard.
- Tiếp nhận, xử lý và cung cấp kết quả từ thành phần ML.
- Đảm bảo validation, xử lý lỗi, response thống nhất, logging và tài liệu API.

Chi tiết chức năng được quản lý trong `SYSTEM_SCOPE.md`; chi tiết endpoint được quản lý trong `API_SPECIFICATION.md`.

## 4. Integration Boundaries

- **Frontend:** Thống nhất API contract và cung cấp dữ liệu để giao diện sử dụng.
- **Data Engineer:** Backend đã cấp quyền đọc hai bảng Operational. DE phụ trách ingestion và xử lý dữ liệu. Hai bên còn cần thống nhất cách cung cấp Processed Data cho Backend.
- **AI Engineer:** Thống nhất bài toán ML, input/output và phương thức tích hợp model.

Backend không thay thế trách nhiệm xử lý dữ liệu của DE hoặc xây dựng, huấn luyện và đánh giá mô hình của AI Engineer.

## 5. Technology Stack

Các công nghệ được thống nhất sử dụng cho Backend:

| Thành phần | Công nghệ |
|---|---|
| Programming Language | Python |
| Framework | FastAPI |
| Database | PostgreSQL 18 trong Docker |
| Validation | Pydantic |
| ORM | SQLAlchemy |
| Migration | Alembic |
| ASGI Server | Uvicorn |
| Database Driver | psycopg |
| Authentication | JWT (PyJWT) |
| Password Hashing | Argon2 |
| Containerization | Docker Compose V2 |

**Architecture:** Layered Architecture.

**API Communication:** RESTful API.

## 6. Database Architecture

Backend quản lý hai database PostgreSQL độc lập theo [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md). Mỗi database có SQLAlchemy Engine, Connection Pool và Session Factory riêng. Backend khởi tạo Engine một lần cho mỗi tiến trình khi có cấu hình tương ứng.

### 6.1. Quản lý kết nối

| Database | Cấu hình | Session Factory | Dependency |
|---|---|---|---|
| Account | `ACCOUNT_DB_*` hoặc `ACCOUNT_DATABASE_URL` | `AccountSessionLocal` | `AccountDbSession` |
| Operational | `OPERATIONAL_DB_*` hoặc `OPERATIONAL_DATABASE_URL` | `OperationalSessionLocal` | `OperationalDbSession` |

- Dùng [.env.example](../.env.example) làm mẫu. Khi chạy trực tiếp, URL đầy đủ được ưu tiên trong từng nhóm. Các biến `DB_*` và `DATABASE_URL` cũ cần được chuyển sang cấu hình tương ứng.
- Account là bắt buộc. Khi chạy trực tiếp, có thể bỏ trống cả URL, username và password của Operational khi chỉ chạy Account. Khi đó API cần Operational trả HTTP 503.
- Controller nhận Session qua FastAPI Dependency Injection và truyền cho service. Dependency đóng Session khi request kết thúc. Xác thực và phân quyền luôn dùng Account.
- Khi chạy trực tiếp, dùng `python -m app.db.seed` sau khi tạo các bảng Account. Seed không cần Operational.
- Compose truyền tên service và thông tin đăng nhập riêng cho từng database, tự chạy migration và seed. Toàn bộ hệ thống yêu cầu cả Account và Operational. Các tác vụ khởi tạo không cần khóa JWT. Loader dùng kết nối Operational riêng, còn seed chỉ cần kết nối Account và thông tin Admin.

### 6.2. Kiểm tra kết nối

`GET /api/v1/health` chạy `SELECT 1` độc lập trên từng database đã cấu hình. Các trường `data.databases.account` và `data.databases.operational` có giá trị `up` hoặc `down`. Operational chưa cấu hình trả `not_configured`. API trả HTTP 503 nếu có kết nối `down`, các trường hợp còn lại trả HTTP 200.

Health Check xác nhận kết nối của API. Tác vụ `de-reader` kiểm tra riêng quyền đọc và sự hiện diện của dữ liệu trước khi API khởi động. Cả hai bước đều chưa xác nhận pipeline ingestion của DE.

### 6.3. Kiểm thử

Chạy `python -m pytest -q` trong thư mục backend. Mặc định kiểm thử dùng SQLite trong bộ nhớ. Để kiểm tra khóa PostgreSQL và database đích, export `TEST_ACCOUNT_DATABASE_URL` và `TEST_OPERATIONAL_DATABASE_URL` trong shell, dùng hai database kiểm thử riêng với driver `postgresql+psycopg`. Tài khoản kiểm thử Account cần quyền tạo schema tạm.

Các ca [nạp CSV](../tests/test_data_loader.py) và [khởi tạo Operational](../tests/test_operational_init.py) dùng PostgreSQL tạm để kiểm tra trùng mã, rollback, nạp bổ sung và quyền DE. Cần có `pg_config`, `initdb`, `pg_ctl` và môi trường hỗ trợ Unix socket.

## 7. Triển khai bằng Docker Compose

Khi khởi tạo lần đầu, API chờ cả bước tạo tài khoản và bước kiểm tra dữ liệu Operational. FE cũng cần chuẩn bị hai thư mục CSV. Xem [README](../README.md) để chạy hệ thống và [DOCKER_DEPLOYMENT.md](DOCKER_DEPLOYMENT.md) để tra cứu thứ tự khởi động, quyết định kỹ thuật, kết quả kiểm thử và việc còn mở.
