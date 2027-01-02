# PROJECT_OVERVIEW

## 1. Project Overview

### 1.1. Đề tài ban đầu

Xây dựng nền tảng trực quan hóa và vận hành data pipeline trong không gian 3D tích hợp AI hỗ trợ ra quyết định.

### 1.2. Định hướng hiện tại

MVP được định hướng phát triển thành:

**Nền tảng khai thác dữ liệu (Data Mining) và ứng dụng Machine Learning (ML) trên dữ liệu logistics/giao hàng, cung cấp kết quả phân tích và dự đoán nhằm hỗ trợ ra quyết định.**

## 2. Project Objectives

Các mục tiêu chính của hệ thống:

- Tiếp nhận và xử lý dữ liệu phục vụ quá trình khai thác dữ liệu.
- Ứng dụng Data Mining để phân tích dữ liệu logistics/giao hàng.
- Ứng dụng Machine Learning để xây dựng các mô hình phân tích và dự đoán.
- Cung cấp kết quả phân tích và dự đoán thông qua Dashboard.
- Hỗ trợ người dùng theo dõi và khai thác thông tin phục vụ quá trình ra quyết định.

## 3. Project Scope & Direction

### 3.1. MVP Focus

MVP tập trung vào các hoạt động chính:

- Data Ingestion và xử lý dữ liệu.
- Data Mining và phân tích dữ liệu.
- Ứng dụng Machine Learning.
- Cung cấp và trực quan hóa kết quả trên Dashboard.

### 3.2. Future Development Direction

Các định hướng sau chưa thuộc trọng tâm MVP:

- Trực quan hóa và vận hành data pipeline trong không gian 3D.
- Sử dụng Airflow.
- Quản lý và vận hành pipeline ở mức nâng cao.

Các nội dung này được xem xét trong hướng phát triển mở rộng của project.

## 4. Data Source

Backend nạp các file CSV LaDe vào hai bảng đơn hàng của Operational Database. Đây là nguồn dữ liệu đầu vào mà Backend cung cấp cho DE thực hiện ingestion.

LaDe không phải đối tượng chức năng mà người dùng cần quản lý hoặc khám phá trên nền tảng.

Hệ thống được định hướng phục vụ phân tích hoạt động logistics/giao hàng, không phải xây dựng một nền tảng quản lý dataset.

## 5. Team Structure & Responsibilities

Project được triển khai với sự tham gia của các nhóm chuyên môn:

| Team | Responsibilities |
|---|---|
| Frontend | Xây dựng giao diện, chức năng đăng nhập, Dashboard, trực quan hóa và hiển thị kết quả; tích hợp với Backend API. |
| Backend | Xây dựng REST API, xử lý nghiệp vụ phía server, truy xuất dữ liệu, xác thực và phân quyền, tích hợp với DE và thành phần ML, cung cấp dữ liệu cho Frontend. |
| Data Engineer (DE) | Tiếp nhận dữ liệu, kiểm tra chất lượng, làm sạch, xử lý và biến đổi dữ liệu để tạo Processed Data. |
| AI Engineer | EDA, Data Mining, Feature Engineering, xác định bài toán ML, xây dựng, huấn luyện, đánh giá mô hình và triển khai prediction/inference. |

### 5.1. Team Responsibilities Boundary

Các nhóm chịu trách nhiệm trong phạm vi chuyên môn của mình.

- Backend không thay thế công việc xử lý và biến đổi dữ liệu của DE.
- Backend không đảm nhiệm việc phân tích, xây dựng, huấn luyện và đánh giá mô hình của AI Engineer.
- Ranh giới giữa Data Transformation của DE và Feature Engineering của AI Engineer cần được các thành viên thống nhất.
- Việc trao đổi dữ liệu và tích hợp giữa các nhóm cần được thống nhất trong quá trình phát triển.

## 6. High-level System Data Flow

**Phần Backend đã kiểm chứng** — LaDe CSV → Backend Data Loader → Operational Database → tài khoản DE đọc được dữ liệu.

**Luồng dự kiến từ nguồn Operational** — Kết quả ingestion thực tế cần được DE xác nhận.

**Operational Database → Ingestion (DE) → Raw Data → DE Processing → Processed Data → Data Mining / ML → Analysis & Prediction Results → Backend API → Frontend Dashboard**

Mô tả các giai đoạn:

1. **Data Source:** Operational cung cấp dữ liệu đơn lấy hàng và giao hàng.
2. **Ingestion:** DE trích xuất dữ liệu từ Operational vào hệ thống dữ liệu của DE.
3. **Raw Data:** Lưu trữ dữ liệu đầu vào trước khi được xử lý.
4. **DE Processing:** Data Engineer thực hiện kiểm tra, làm sạch và biến đổi dữ liệu.
5. **Processed Data:** Dữ liệu sau quá trình xử lý của DE.
6. **Data Mining / ML:** Thực hiện phân tích dữ liệu và ứng dụng Machine Learning.
7. **Analysis & Prediction Results:** Tạo ra kết quả phân tích và dự đoán.
8. **Backend API:** Cung cấp dữ liệu và kết quả cho các thành phần sử dụng.
9. **Frontend Dashboard:** Hiển thị thông tin và kết quả cho người dùng.

Đây là luồng logic tổng quát ở cấp độ hệ thống. Chi tiết triển khai, giao tiếp và tích hợp giữa các thành phần sẽ được xác định trong các tài liệu chuyên biệt.

## 7. General Technical Direction

- **Database:** Backend sử dụng hai database PostgreSQL độc lập, Account và Operational. Xem [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).
- **Architecture:** Hệ thống có sự phối hợp giữa Frontend, Backend, Data Engineer và thành phần Machine Learning.
- **Integration:** Backend đóng vai trò cung cấp API và kết nối các thành phần liên quan trong hệ thống.

Technology Stack đã thống nhất của Backend được quản lý tại `BACKEND_CONTEXT.md`. Các phương án tích hợp và công nghệ chưa được xác định vẫn cần được nhóm thống nhất.

## 8. Related Documents

Các tài liệu chuyên biệt được sử dụng để quản lý thông tin chi tiết của project:

| Document | Purpose |
|---|---|
| `SYSTEM_SCOPE.md` | Phạm vi và chức năng của toàn bộ hệ thống. |
| `BACKEND_CONTEXT.md` | Bối cảnh, trách nhiệm và định hướng phát triển Backend. |
| `DATABASE_SCHEMA.md` | Thiết kế cấu trúc và quan hệ database. |
| [DOCKER_DEPLOYMENT.md](DOCKER_DEPLOYMENT.md) | Kiến trúc Docker, nạp dữ liệu, quyền truy cập Operational và trạng thái triển khai Backend. |
| `API_SPECIFICATION.md` | Đặc tả API của hệ thống. |
| `AI_WORKING_GUIDELINES.md` | Quy tắc làm việc và sử dụng context của AI. |

---

**Note:** Tài liệu này chỉ quản lý thông tin tổng quan của project. Chi tiết chức năng, thiết kế kỹ thuật và trạng thái triển khai cần được quản lý trong tài liệu chuyên biệt tương ứng.
