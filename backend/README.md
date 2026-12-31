# VASHAExpress Backend

Backend FastAPI dùng hai database PostgreSQL. **Account** phục vụ đăng nhập và phân quyền. **Operational** lưu đơn hàng và có thể bỏ qua nếu chỉ chạy Account.

## 1. Cài thư viện

Cần Python 3.11 trở lên và PostgreSQL đang chạy. Mở terminal tại `backend/` và kích hoạt môi trường Python của dự án. Nếu chưa có, tạo bằng `python -m venv .venv` rồi kích hoạt `.venv`.

```bash
python -m pip install -r requirements.txt
```

## 2. Tạo database trống

Trong công cụ quản lý PostgreSQL, chạy riêng từng lệnh cho database chưa tồn tại. Bỏ qua lệnh thứ hai nếu chỉ dùng Account.

```sql
CREATE DATABASE vashaexpress_account;
CREATE DATABASE vashaexpress_operational;
```

Alembic sẽ tạo bảng và index ở bước 4. Không cần chạy thêm các file SQL trong `database/scripts/`.

## 3. Cấu hình `.env`

Sao chép [.env.example](.env.example) thành `.env` nếu chưa có. Giữ nguyên host, port và tên database nếu dùng cấu hình mặc định. Tài khoản PostgreSQL cần quyền tạo bảng, tạo index và đọc ghi dữ liệu trong database tương ứng.

| Biến | Giá trị |
|---|---|
| `ACCOUNT_DB_USERNAME`, `ACCOUNT_DB_PASSWORD` | Tài khoản PostgreSQL cho Account |
| `OPERATIONAL_DB_USERNAME`, `OPERATIONAL_DB_PASSWORD` | Tài khoản PostgreSQL cho Operational. Nếu bỏ qua, để trống cả hai và `OPERATIONAL_DATABASE_URL` |
| `JWT_SECRET` | Khóa bí mật tối thiểu 32 ký tự, tạo bằng lệnh bên dưới |
| `SEED_ADMIN_USERNAME`, `SEED_ADMIN_PASSWORD` | Tên đăng nhập ứng dụng (mặc định `admin`) và mật khẩu ban đầu dài 8–128 ký tự |

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Dán kết quả vào `JWT_SECRET` và lưu `.env`. Không commit file này.

## 4. Chạy migration

Dùng các lệnh sau cho database trống hoặc đã được Alembic quản lý. Nếu trước đây đã tạo bảng thủ công, hãy đối chiếu schema và lịch sử migration trước khi chạy.

**Account** — tạo hoặc cập nhật 5 bảng tài khoản và phân quyền.

```bash
python -m alembic -n account upgrade head
```

**Operational** — chỉ chạy khi đã cấu hình để tạo hoặc cập nhật `pickup_orders` và `delivery_orders`.

```bash
python -m alembic -n operational upgrade head
```

### Nạp dữ liệu vào Operational

Sau khi chạy migration Operational, đặt các file CSV vào `data/delivery/` và `data/pickup/`. Từ thư mục `backend`, chọn năm giả lập và kiểm tra CSV trước khi nạp.

```bash
python -m database.scripts.load_lade --year 2026 --check data/delivery/*.csv data/pickup/*.csv
python -m database.scripts.load_lade --year 2026 data/delivery/*.csv data/pickup/*.csv
```

Chạy lệnh thứ hai sau khi kiểm tra thành công. Đối chiếu số dòng đã nạp với số bản ghi trong `delivery_orders` và `pickup_orders`.

## 5. Khởi tạo Admin và chạy Backend

Chạy seed lần đầu sau khi migration Account thành công.

```bash
python -m app.db.seed
```

Khi thấy `Seed hoàn tất`, xóa giá trị `SEED_ADMIN_PASSWORD` khỏi `.env` rồi khởi động API.

```bash
python -m uvicorn app.main:app --reload
```

Những lần sau, chỉ cần chạy lại Uvicorn. Khi có migration mới, chạy lại bước 4 trước khi khởi động.

## 6. Kiểm tra và đăng nhập

1. Mở [Health Check](http://127.0.0.1:8000/api/v1/health). Mỗi database đã cấu hình phải báo `up`. Nếu bỏ qua Operational, trạng thái `not_configured` là bình thường.
2. Mở [Swagger UI](http://127.0.0.1:8000/docs), chọn `POST /api/v1/auth/login` → **Try it out** → nhập tài khoản Admin → **Execute**.
3. Nếu `must_change_password` là `true`, đổi mật khẩu qua `PATCH /api/v1/users/me/password` rồi đăng nhập lại.
4. Gọi `GET /api/v1/users`. HTTP 200 kèm danh sách tài khoản xác nhận đăng nhập và phân quyền Admin hoạt động.

## 7. Chạy kiểm thử

Từ thư mục `backend`, kích hoạt môi trường ảo và cài thư viện theo mục 1.
Để chạy toàn bộ bộ kiểm thử, dùng lệnh sau:

```bash
python -m pytest tests/ -q -r a
```

Để chạy riêng một file, truyền đường dẫn tới file đó. Ví dụ:

```bash
python -m pytest tests/test_admin_protection.py -q -r a
```

### Chuẩn bị database kiểm thử

- **Các ca thông thường** dùng SQLite trong bộ nhớ theo cấu hình mặc định.
  Pytest tự tạo dữ liệu mẫu.
- **Ca kiểm tra hai Admin vô hiệu hóa nhau đồng thời** cần PostgreSQL. Để
  pytest tự khởi động và dọn PostgreSQL tạm, chạy bằng tài khoản thường trong
  môi trường hỗ trợ Unix socket. PostgreSQL server phải được cài, với
  `pg_config` trong `PATH` và `initdb`, `pg_ctl` trong thư mục do
  `pg_config --bindir` trả về. Nếu dùng PostgreSQL có sẵn, đặt
  `TEST_ACCOUNT_DATABASE_URL` trỏ tới database kiểm thử. Tài khoản kết nối cần
  quyền tạo schema.
- **Ca kiểm tra kết nối hai database** cần đặt cả `TEST_ACCOUNT_DATABASE_URL`
  và `TEST_OPERATIONAL_DATABASE_URL` trỏ tới hai database kiểm thử riêng.
  Nếu thiếu một trong hai biến, pytest báo ca này là `skipped`.
