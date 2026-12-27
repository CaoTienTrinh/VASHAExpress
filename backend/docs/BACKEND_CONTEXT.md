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

Đây là phân lớp trong ứng dụng, không đồng nghĩa với kiến trúc microservices.

## 3. Backend Responsibilities

Backend phụ trách:
- Phát triển và duy trì RESTful API.
- Triển khai nghiệp vụ phía server theo phạm vi hệ thống.
- Quản lý truy cập và phân quyền.
- Truy xuất, cung cấp dữ liệu phục vụ phân tích hoạt động giao nhận (Logistics Analytics) để Frontend hiển thị trên Dashboard.
- Tiếp nhận, xử lý và cung cấp kết quả từ thành phần ML.
- Đảm bảo validation, xử lý lỗi, response thống nhất, logging và tài liệu API.

Chi tiết chức năng được quản lý trong `SYSTEM_SCOPE.md`; chi tiết endpoint được quản lý trong `API_SPECIFICATION.md`.

## 4. Integration Boundaries

- **Frontend:** Thống nhất API contract và cung cấp dữ liệu để giao diện sử dụng.
- **Data Engineer:** Phối hợp về schema, nguồn dữ liệu và phương thức truy xuất Raw Data/Processed Data.
- **AI Engineer:** Thống nhất bài toán ML, input/output và phương thức tích hợp model.

Backend không thay thế trách nhiệm xử lý dữ liệu của DE hoặc xây dựng, huấn luyện và đánh giá mô hình của AI Engineer.

## 5. Technology Stack

Các công nghệ được thống nhất sử dụng cho Backend:

| Thành phần | Công nghệ |
|---|---|
| Programming Language | Python |
| Framework | FastAPI |
| Database | PostgreSQL |
| Validation | Pydantic |
| ORM | SQLAlchemy |
| Migration | Alembic |
| ASGI Server | Uvicorn |
| Database Driver | psycopg |
| Authentication | JWT (PyJWT) |
| Password Hashing | Argon2 |
| Containerization | Docker |

**Architecture:** Layered Architecture.

**API Communication:** RESTful API.
