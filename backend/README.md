# VASHAExpress Backend

Docker Compose chạy FastAPI và hai database PostgreSQL 18. **Account** quản lý tài khoản và phân quyền. **Operational** lưu đơn hàng để Data Engineer (DE) đọc dữ liệu.

Cài và mở Docker Desktop hoặc khởi động Docker Engine có Compose V2. Chạy các lệnh dưới đây trong thư mục `backend/`. Không cần cài riêng Python hay PostgreSQL trên máy.

## 1. Chuẩn bị dữ liệu LaDe

**Cả FE và DE đều cần dữ liệu khi khởi tạo lần đầu.** API chỉ khởi động sau khi tài khoản DE đọc được dữ liệu từ cả hai bảng.

1. Link dữ liệu: https://drive.google.com/file/d/1HrdggEH5nWyByJ9kZxtackV1mmiCEuRo/view?usp=sharing
2. Giải nén nếu cần, rồi chép trực tiếp hai thư mục `delivery` và `pickup` vào `backend/data/`. Giữ nguyên tên file và tiêu đề cột CSV.

```text
backend/data/
├── delivery/
│   ├── delivery_cq.csv
│   └── ...
└── pickup/
    ├── pickup_cq.csv
    └── ...
```

Mỗi thư mục cần ít nhất một file có dữ liệu, đúng mẫu `delivery_*.csv` hoặc `pickup_*.csv`.

## 2. Cấu hình môi trường

Nếu chưa có `.env`, sao chép [`.env.example`](.env.example) bằng lệnh sau. Nếu đã có, đối chiếu với file mẫu và bổ sung các biến còn thiếu.

```bash
cp .env.example .env
```

Mở `.env`, **tự đặt mật khẩu riêng cho từng tài khoản** và điền đủ 7 biến dưới đây. Không commit `.env`.

Giữ nguyên tên đăng nhập PostgreSQL sau lần khởi tạo đầu tiên. Đổi username trong `.env` có thể tạo tài khoản mới trong khi tài khoản cũ vẫn còn quyền truy cập.

| Biến | Cách điền |
|---|---|
| `ACCOUNT_ADMIN_PASSWORD`, `OPERATIONAL_ADMIN_PASSWORD` | Mỗi container có tài khoản `postgres` riêng để tạo bảng và cấp quyền. Đặt hai mật khẩu khác nhau |
| `ACCOUNT_DB_PASSWORD`, `OPERATIONAL_DB_PASSWORD` | Mật khẩu cho `account_user` và `operational_user` mà API sử dụng |
| `DE_READER_PASSWORD` | Mật khẩu cho `de_reader`, chỉ đọc hai bảng đơn hàng |
| `SEED_ADMIN_PASSWORD` | Mật khẩu ban đầu của tài khoản ứng dụng `admin`, dài 8–128 ký tự |
| `JWT_SECRET` | Khóa ngẫu nhiên ít nhất 32 ký tự. Có thể chạy `openssl rand -hex 32` rồi dán kết quả |

`LADE_DATA_YEAR` mặc định là `2022` để bổ sung năm cho các mốc thời gian trong CSV. Chọn năm trước khi nạp vì `--sync` giữ nguyên các đơn đã có.

Nếu FE dùng cổng khác `3000`, thêm đúng origin (ví dụ `http://localhost:5173`) vào mảng `ALLOWED_ORIGINS`, giữ lại origin của Swagger.

## 3. Khởi chạy và kiểm tra

```bash
docker compose config -q
docker compose up -d --build
```

Nếu lệnh đầu báo lỗi, sửa `.env` trước khi chạy tiếp. Compose tự tạo bảng, khởi tạo Admin và phân quyền, nạp CSV rồi kiểm tra quyền đọc của DE. Lần nạp đầu có thể mất nhiều phút. Trong lúc chờ, mở terminal thứ hai tại `backend/` và chạy `docker compose logs -f data-loader` để xem tiến độ.

Khi lệnh khởi chạy kết thúc, chạy `docker compose ps -a` và đối chiếu trạng thái sau.

| Service | Trạng thái khi hoàn tất |
|---|---|
| `account-db`, `operational-db`, `api` | `healthy` |
| `migration`, `account-seed`, `data-loader`, `de-reader` | `Exited (0)` — đã chạy thành công và tự dừng |

Mở [Health Check](http://localhost:8000/api/v1/health). Backend sẵn sàng khi HTTP trả về `200` và cả `account`, `operational` đều báo `up`.

## 4. Frontend — đăng nhập và gọi API

1. Mở [Swagger UI](http://localhost:8000/docs). Chọn `POST /api/v1/auth/login` → **Try it out**. Nhập `SEED_ADMIN_USERNAME` (mặc định `admin`) và `SEED_ADMIN_PASSWORD` → **Execute**.
2. Nếu `must_change_password` là `true`, gọi `PATCH /api/v1/users/me/password` với `current_password` và `new_password`. Đăng nhập lại bằng mật khẩu mới.
3. Gọi `GET /api/v1/users`. HTTP `200` xác nhận Admin có quyền xem tài khoản. Có thể để trống `SEED_ADMIN_PASSWORD` trong `.env` sau khi tạo Admin.

Dùng base URL `http://localhost:8000/api/v1`. Bật gửi cookie cho cả đăng nhập và các yêu cầu tiếp theo bằng `credentials: "include"` (fetch) hoặc `withCredentials: true` (Axios). Dùng cùng tên host cho FE và API, tránh trộn `localhost` với `127.0.0.1`.

## 5. Data Engineer — kết nối Operational

Từ máy chạy Docker, tạo kết nối PostgreSQL bằng các giá trị sau.

| Thông số | Giá trị mặc định |
|---|---|
| Host / Port | `127.0.0.1` / `5433` (`OPERATIONAL_HOST_PORT`) |
| Database / Schema | `vashaexpress_operational` / `public` |
| Username / Password | `de_reader` / giá trị `DE_READER_PASSWORD` |

Docker chuyển tiếp `127.0.0.1:5433` trên máy host đến `operational-db:5432` trong Docker. DE và API cùng truy cập một database.

Chạy hai truy vấn sau để xác nhận cả hai bảng đều có dữ liệu trước khi ingestion.

```sql
SELECT COUNT(*) FROM public.delivery_orders;
SELECT COUNT(*) FROM public.pickup_orders;
```

Mỗi bảng có khóa chính `order_id` riêng. Cùng một mã có thể xuất hiện ở cả hai bảng. Nếu chạy ingestion trong container khác, `127.0.0.1` trỏ về chính container đó.

## 6. Dừng, chạy lại và bổ sung dữ liệu

- `docker compose down` dừng hệ thống và giữ dữ liệu. **Thêm `-v` sẽ xóa cả hai database**, bao gồm tài khoản đã tạo.
- `docker compose up -d` chạy lại và bỏ qua từng bảng đã có **ít nhất một dòng**, kể cả khi dữ liệu chưa đầy đủ. Thêm `--build` nếu mã backend thay đổi.
- Để bổ sung đơn còn thiếu, chuẩn bị CSV ở cả hai thư mục rồi chạy `docker compose run --rm data-loader --sync` khi hệ thống đang chạy. Lệnh chỉ thêm mã còn thiếu trong từng bảng và giữ nguyên bản ghi cũ.

Xem [tài liệu triển khai Docker](docs/DOCKER_DEPLOYMENT.md) để tra cứu quyền truy cập, volume và thứ tự khởi động.

## Khi gặp lỗi

- **API chưa chạy** — Xem `docker compose ps -a`. Nếu service có mã thoát khác 0, xem log bằng `docker compose logs <tên-service>`, sửa lỗi rồi chạy lại bước 3.
- **Trùng cổng** — Đổi `API_HOST_PORT` hoặc `OPERATIONAL_HOST_PORT` trong `.env`. Cập nhật URL, `ALLOWED_ORIGINS` hoặc cổng kết nối DE tương ứng.
- **Sai mật khẩu sau khi sửa `.env`** — Hai biến `*_ADMIN_PASSWORD` của PostgreSQL chỉ đặt mật khẩu khi tạo volume lần đầu. Dùng lại mật khẩu đã khởi tạo. Thay `SEED_ADMIN_PASSWORD` cũng không đặt lại mật khẩu Admin đã tồn tại.
