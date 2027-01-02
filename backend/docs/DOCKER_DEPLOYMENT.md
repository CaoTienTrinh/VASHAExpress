# Triển khai Backend bằng Docker Compose

## 1. Mục tiêu và phạm vi

FE và DE có thể chạy cùng một cấu hình local. Compose khởi tạo hai database, tài khoản ứng dụng và nguồn đơn hàng LaDe. Xem [README](../README.md) để tải dữ liệu, cấu hình môi trường và chạy lần đầu.

**Trạng thái hiện tại** — Backend đã kiểm tra được việc nạp CSV và đọc dữ liệu bằng tài khoản DE. Việc chạy pipeline ingestion thực tế vẫn cần DE xác nhận. Xem kết quả kiểm thử ở mục 12.

## 2. Kiến trúc

```text
Máy host                         Docker Compose
FE → localhost:8000        →     api:8000 ───→ account-db:5432 → account_db_data
                                    │
                                    ▼
DE → 127.0.0.1:5433        →     operational-db:5432 → operational_db_data
                                    ▲
backend/data/ (chỉ đọc)    →     data-loader
```

Hai container PostgreSQL 18 có tài khoản và volume riêng. API và các tác vụ khởi tạo dùng chung image Python do Compose build tại service `migration`.

## 3. Trách nhiệm của các service

| Service | Vòng đời | Công việc |
|---|---|---|
| `account-db` | Chạy liên tục | Lưu người dùng, vai trò, quyền và refresh token |
| `operational-db` | Chạy liên tục | Lưu đơn giao và đơn lấy hàng |
| `migration` | Chạy xong rồi dừng | Chạy Alembic cho Account rồi Operational, tạo và cấp quyền cho hai tài khoản ứng dụng |
| `account-seed` | Chạy xong rồi dừng | Bổ sung vai trò, quyền còn thiếu, cấp quyền cho ADMIN và tạo Admin đầu tiên nếu chưa có |
| `data-loader` | Chạy xong rồi dừng | Chọn bảng cần nạp và nhập CSV vào Operational |
| `de-reader` | Chạy xong rồi dừng | Cấp quyền đọc, đăng nhập thử và kiểm tra dữ liệu ở cả hai bảng |
| `api` | Chạy liên tục | Phục vụ FastAPI, xác thực, quản lý tài khoản và phân quyền |

## 4. Trình tự khởi động

```text
account-db + operational-db
             ↓
         migration
         ↙       ↘
account-seed    data-loader
       │             ↓
       │         de-reader
       └─────→ api ←─┘
```

1. `depends_on` với `service_healthy` buộc migration chờ cả hai PostgreSQL vượt qua kiểm tra `pg_isready`.
2. Các bước sau dùng `service_completed_successfully`. Tác vụ kết thúc với `Exited (0)` cho phép bước phụ thuộc chạy tiếp. Seed và nạp CSV có thể chạy song song.
3. API chờ cả seed và kiểm tra DE thành công. Vì vậy, khi khởi tạo lần đầu, thiếu CSV có thể chặn cả API đăng nhập dù Account đã sẵn sàng.
4. Healthcheck của API gọi `GET /api/v1/health` để kiểm tra kết nối hai database. Kiểm tra này không đếm đơn hàng hay chạy pipeline DE.

Khi khởi động thất bại, dùng `docker compose ps -a` và `docker compose logs <tên-service>` để tìm bước lỗi. Các tác vụ đã hoàn tất có thể đã lưu dữ liệu độc lập.

## 5. Tài khoản và phân quyền

| Tên mặc định | Biến mật khẩu | Nơi sử dụng |
|---|---|---|
| `postgres` trên Account | `ACCOUNT_ADMIN_PASSWORD` | Quản trị Account, migration và cấp quyền |
| `postgres` trên Operational | `OPERATIONAL_ADMIN_PASSWORD` | Quản trị Operational, migration và cấp quyền cho ứng dụng, DE |
| `account_user` | `ACCOUNT_DB_PASSWORD` | API và seed đọc ghi dữ liệu tài khoản, sử dụng sequence |
| `operational_user` | `OPERATIONAL_DB_PASSWORD` | API và loader đọc ghi hai bảng đơn hàng, tạo bảng tạm |
| `de_reader` | `DE_READER_PASSWORD` | DE đọc hai bảng đơn hàng |
| `admin` | `SEED_ADMIN_PASSWORD` | Đăng nhập ứng dụng lần đầu và đổi mật khẩu |

Mỗi máy chủ PostgreSQL trong Docker có một tài khoản `postgres` độc lập nên có thể đặt mật khẩu khác nhau. API dùng các tài khoản có quyền giới hạn. Vai trò ADMIN trong ứng dụng chỉ quản lý quyền nghiệp vụ.

### Cấu hình Compose truyền cho từng service

| Service | Cấu hình được nhận |
|---|---|
| `account-db`, `operational-db` | Mỗi container nhận tên database và mật khẩu quản trị tương ứng |
| `migration` | Kết nối và mật khẩu quản trị của hai database, thông tin hai role ứng dụng cần tạo |
| `account-seed` | Kết nối Account bằng role ứng dụng và thông tin Admin ban đầu |
| `data-loader` | Kết nối Operational bằng role ứng dụng và `LADE_DATA_YEAR` |
| `de-reader` | Host và tên database Operational, mật khẩu quản trị Operational và thông tin đăng nhập DE |
| `api` | Hai kết nối bằng role ứng dụng, `JWT_SECRET`, `COOKIE_SECURE` và `ALLOWED_ORIGINS` |

Chỉ API nhận khóa JWT. Compose vẫn yêu cầu khai báo khóa này khi kiểm tra cấu hình toàn dự án.

## 6. Mạng và cổng

- API kết nối tới `account-db:5432` và `operational-db:5432`. Hai tên máy khác nhau cho phép dùng cùng số cổng. Account chỉ nằm trong mạng nội bộ `account`.
- Compose đặt host theo tên service và dùng cổng mặc định của ứng dụng. `ACCOUNT_DB_PORT` và `OPERATIONAL_DB_PORT` trong file mẫu dùng khi chạy trực tiếp, không được Compose chuyển vào API.
- `OPERATIONAL_HOST_PORT` mặc định là `5433` để tránh trùng với PostgreSQL local. Docker chuyển tiếp kết nối từ `127.0.0.1:5433` tới chính `operational-db:5432`. API và DE đọc cùng dữ liệu.
- `API_HOST_PORT` mặc định là `8000`. Cả hai cổng công bố trên host chỉ lắng nghe tại `127.0.0.1`.

## 7. Khởi tạo dữ liệu Operational

**Chọn bảng.** Khi khởi động, loader dùng `EXISTS` riêng cho từng bảng. Nếu chỉ Delivery đã có dữ liệu, loader chỉ đọc Pickup và ngược lại. Khi cả hai bảng đều có dữ liệu, loader bỏ qua CSV. Chỉ một dòng cũng đủ để bỏ qua bảng, kể cả khi dữ liệu chưa đầy đủ.

**Đọc và kiểm tra.** Loader đọc lần lượt `data/delivery/delivery_*.csv` và `data/pickup/pickup_*.csv` theo loại đơn. Mỗi thư mục cần nạp phải có CSV hợp lệ. Loader kiểm tra tên file, tiêu đề, số ô, kiểu dữ liệu và mã đơn. Nếu thiếu cột `order_id`, loader chấp nhận `package_id` thay thế. File chỉ có tiêu đề sẽ gây lỗi.

**Thời gian.** Các giá trị `MM-DD HH:MM:SS` được bổ sung năm từ `LADE_DATA_YEAR` (mặc định `2022` khi thiếu hoặc để trống) và gắn múi giờ `Asia/Shanghai`. Cột `ds` giữ mã tháng/ngày gốc. Chọn năm trước khi nạp vì chạy lại với năm khác sẽ không sửa các mã đã có.

**Ghi dữ liệu.** Với từng file, loader dùng PostgreSQL `COPY FROM STDIN` để chuyển từng dòng vào bảng tạm `lade_stage` trong Operational. Tiếp theo, `INSERT ... ON CONFLICT (order_id) DO NOTHING` chỉ thêm mã còn thiếu vào bảng đích. Loader ghi log số dòng đọc, thêm và bỏ qua rồi xóa bảng tạm để xử lý file kế tiếp.

Toàn bộ các file đã chọn dùng chung một giao dịch. Nếu một file lỗi, PostgreSQL hoàn tác cả đợt nạp. Chỉ dòng log xác nhận commit cuối cùng mới xác nhận dữ liệu của đợt đó đã được lưu.

**Bổ sung dữ liệu.** Dùng `docker compose run --rm data-loader --sync` để đọc lại cả hai thư mục. Lệnh giữ nguyên bản ghi cũ, kể cả khi CSV đã sửa hoặc xóa một đơn. Xem [quy tắc khóa chính](DATABASE_SCHEMA.md#33-phạm-vi-của-order_id).

## 8. Lưu trữ và thay đổi mật khẩu

- `docker compose down` giữ hai volume. **`docker compose down -v` xóa cả dữ liệu Account và Operational.** CSV trên máy host vẫn được giữ.
- Hai mật khẩu `postgres` chỉ được áp dụng khi PostgreSQL khởi tạo thư mục dữ liệu trống. Với volume cũ, cần đồng bộ mật khẩu thực tế trong PostgreSQL và cấu hình trước khi kết nối lại.
- Các bước `migration` và `de-reader` đặt lại mật khẩu cho các role PostgreSQL do script quản lý khi chạy thành công. Nếu đổi mật khẩu, cập nhật cả cấu hình của bên kết nối.
- Giữ nguyên `ACCOUNT_DB_USERNAME`, `OPERATIONAL_DB_USERNAME` và `DE_READER_USERNAME` khi dùng lại volume. Script tìm role theo tên. Nếu đổi sang tên mới, role cũ vẫn có thể đăng nhập với quyền cũ sau `docker compose down` và khởi động lại. Khi cần đổi tên, quản trị viên phải kiểm tra và thu hồi quyền của role cũ riêng.
- Khi đã có Admin, seed không đặt lại mật khẩu ứng dụng. Có thể bỏ giá trị `SEED_ADMIN_PASSWORD` sau khi tạo Admin.

## 9. Bàn giao cho Data Engineer

Backend cung cấp địa chỉ Operational, tên database và thông tin đăng nhập riêng của `de_reader`. Xem [README](../README.md) để kiểm tra từ máy host. Service `de-reader` kiểm tra quyền ghi và đăng nhập bằng chính tài khoản này để đọc ít nhất một dòng từ mỗi bảng.

DE phụ trách trích xuất, kiểm tra chất lượng, xử lý và xác nhận kết quả ingestion. Nếu pipeline chạy trong container khác, `127.0.0.1` trỏ về chính container đó. Cấu hình hiện tại chưa chia sẻ mạng với dự án Docker của DE.

## 10. Các file triển khai

| File | Nơi cần xem khi thay đổi |
|---|---|
| [Dockerfile](../Dockerfile), [.dockerignore](../.dockerignore) | Image Python và nội dung được đưa vào build |
| [docker-compose.yml](../docker-compose.yml), [.env.example](../.env.example) | Service, cấu hình, mạng, volume và thứ tự khởi động |
| [data/.gitignore](../data/.gitignore) | Loại CSV đầu vào khỏi Git |
| [init_operational.py](../database/scripts/init_operational.py) | Chọn bảng và file cần nạp |
| [load_lade.py](../database/scripts/load_lade.py) | Kiểm tra CSV, COPY, xử lý trùng và giao dịch |
| [setup_de_reader.py](../database/scripts/setup_de_reader.py) | Quản lý role ứng dụng và quyền đọc của DE |
| [config.py](../app/core/config.py), [session.py](../app/db/session.py) | Tách cấu hình theo tác vụ và quản lý kết nối database |
| [seed.py](../app/db/seed.py) | Khởi tạo Admin và phân quyền ứng dụng |
| [test_data_loader.py](../tests/test_data_loader.py), [test_operational_init.py](../tests/test_operational_init.py) | Kiểm thử nạp lại, hoàn tác, khởi tạo và phân quyền |

## 11. Lý do chọn thiết kế

| Quyết định | Lý do |
|---|---|
| Hai PostgreSQL riêng, tách tài khoản quản trị khỏi API | Tách quyền truy cập và dữ liệu lưu trữ. DE chỉ cần đọc Operational |
| Giữ volume và kiểm tra từng bảng | Tránh nạp lại hàng triệu dòng. Ngưỡng 100.000 dòng không chứng minh đã nạp đủ dữ liệu |
| COPY qua bảng tạm rồi INSERT | Nạp theo luồng và xử lý mã trùng tại từng bảng đích mà không ghi đè dữ liệu |
| Chờ kiểm tra DE trước khi mở API | Một lần khởi chạy chuẩn bị cả API và nguồn dữ liệu. Đổi lại, FE cũng cần CSV khi tạo database mới |

## 12. Kết quả đã kiểm chứng và việc còn mở

Trong lần kiểm thử Docker với 10 file CSV, Backend đã chạy migration, seed, nạp dữ liệu, bỏ qua hai bảng khi chạy lại và trả HTTP 200 với cả hai database ở trạng thái `up`. Tài khoản DE đọc được 4.514.661 dòng Delivery và 6.136.147 dòng Pickup từ máy host, tổng cộng 10.650.808 dòng. PostgreSQL từ chối thao tác DELETE trên cả hai bảng. Các con số này chỉ áp dụng cho bộ dữ liệu đã thử.

Sau khi tách cấu hình từng service, 48/48 bài kiểm thử Backend đã đạt trên PostgreSQL tạm. Bài kiểm tra quyền DE xác nhận cả hai bảng cho phép SELECT và từ chối INSERT, UPDATE, DELETE, TRUNCATE.

Lần kiểm tra Docker với CSV mẫu đã xác nhận đăng nhập, đổi mật khẩu Admin, giữ dữ liệu sau khi dừng và chạy lại, sau đó dùng `--sync` để thêm mã mới mà không tạo dòng trùng.

**Việc còn mở**

- Xác nhận kết nối từ môi trường chạy pipeline thực tế của DE và kết quả ingestion.
- Thống nhất cách Backend nhận Processed Data cho Logistics Analytics.
