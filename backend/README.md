# VASHAExpress Backend

Backend hiện có hai nhóm chức năng. **Accounts** xử lý đăng nhập, tài khoản và phân quyền trên PostgreSQL. **Analytics** đọc 8 báo cáo giao nhận qua API Data Engineering (DE).

## 1. Kiến trúc

Backend tổ chức theo **Modular Monolith**. Một ứng dụng FastAPI đăng ký router của hai module nghiệp vụ. **Accounts** truy cập PostgreSQL qua Repository. **Analytics** dùng Gateway và Adapter để gọi API của DE.

```mermaid
flowchart LR
    Client["Giao diện hoặc Swagger"] --> App["FastAPI · create_app"]
    App --> AR["Accounts router"]
    AR --> AS["Account services"]
    AS --> RP["SqlAccountRepository"]
    RP --> PG[("PostgreSQL")]
    App --> LR["Analytics router"]
    LR --> UC["GetReport"]
    UC --> DEAdapter["DEAnalyticsAdapter"]
    DEAdapter --> DE["DE FastAPI"]
    DE --> DW[("DuckDB Gold")]
```

```text
backend/
├── app/
│   ├── main.py          # Khởi tạo app và đăng ký router
│   ├── accounts/        # Xác thực, người dùng, vai trò và phân quyền
│   ├── analytics/       # Truy vấn thống kê qua Data Engineering
│   ├── core/            # Cấu hình, response, phân trang và kiểm tra controller
│   └── persistence/     # SQLAlchemy Session, BaseCrud và phân trang SQL
├── database/scripts/    # SQL định nghĩa bảng
├── scripts/             # Chạy SQL, seed Admin và tạo khung chức năng Accounts
├── template/            # Phiếu nhận việc và ca nghiệm thu
├── tests/               # Kiểm thử đơn vị và tích hợp
└── report/              # Sổ tay kỹ thuật cho team
```

Cây trên phản ánh source hiện tại. Router Accounts nằm trong `app/accounts/api/v1/` và đăng ký tiền tố `/api/v1`. Bố cục `app/modules/<chức_năng>/` là đề xuất cho bộ khung về sau. [Tổ chức chức năng và phiên bản API](report/11%20-%20Tổ%20chức%20chức%20năng%20và%20phiên%20bản%20API.md)

## 2. Design pattern trong source

| Pattern | Áp dụng trong Backend | Mã nguồn |
|---|---|---|
| Application Factory | `create_app()` ghép router, middleware và HTTP client theo cấu hình. | [main.py](app/main.py) |
| Dependency Injection | FastAPI cấp repository dùng Session của request. Factory đưa DE adapter vào use case. | [deps.py](app/accounts/api/deps.py) · [main.py](app/main.py) |
| Service Layer | Service kiểm tra quy tắc nghiệp vụ và quyết định thời điểm commit. | [user_service.py](app/accounts/application/user_service.py) |
| Repository | Service gọi `AccountRepository`. `SqlAccountRepository` xử lý truy vấn, khóa và phân trang SQL. | [ports.py](app/accounts/ports.py) · [repository.py](app/accounts/repository.py) |
| Ports & Adapters | `GetReport` gọi hợp đồng `AnalyticsGateway`. Adapter gửi GET sang DE, kiểm tra mã báo cáo và ánh xạ phản hồi. | [application.py](app/analytics/application.py) · [adapter.py](app/analytics/adapter.py) |
| Strategy | `ApiKeyAuth` là đối tượng xác thực HTTPX để gắn khóa khi gọi DE. | [adapter.py](app/analytics/adapter.py) |
| Singleton và Template Method | Mỗi lớp CRUD cụ thể có một instance trong mỗi tiến trình. Session được truyền vào từng lời gọi. `DeletableCrud.delete()` gọi `before_delete()` trước khi xóa. | [crud.py](app/persistence/crud.py) |
| DTO | Schema Pydantic định nghĩa dữ liệu đưa qua API. `PageResponse` mô tả danh sách phân trang của Accounts, còn báo cáo Analytics hiện dùng `DataResponse`. | [responses.py](app/core/responses.py) · [schema Analytics](app/analytics/schemas.py) |

**Ví dụ lần theo một request.** Với `GET /api/v1/users?page=1&page_size=20`, controller kiểm tra quyền và nhận `Paging`. Service gọi repository lấy một trang từ PostgreSQL. Kết quả về dưới dạng `data.items` và `data.pagination`. [Controller Users](app/accounts/api/v1/users.py) · [Quy chuẩn response và phân trang](report/10%20-%20Phản%20hồi%20API%20và%20phân%20trang%20dùng%20chung.md)

## 3. Bắt đầu một đầu việc

1. Mở phiếu chức năng, ghi người thực hiện, phạm vi và ca nghiệm thu. [Bảng nhận việc](template/README.md)
2. Tìm router của chức năng rồi lần xuống service hoặc adapter theo sơ đồ. Khai báo `ApiResponse` cho API Accounts. Dùng `PageResponse` và `Paging` cho API danh sách mới cần phân trang.
3. Chạy bài kiểm tra controller và test nghiệp vụ trước khi bàn giao. Các mã `API001`, `API002`, `API003` chỉ vị trí và gợi ý cách sửa. [Kiểm tra controller](app/core/controller_checks.py) · [Mẫu chức năng Accounts](report/09%20-%20CRUD%20dùng%20chung%20và%20phân%20công%20chức%20năng.md)

## 4. Chọn cách chạy

| Mục tiêu | Cách chạy |
|---|---|
| Xem báo cáo và thử Swagger | Docker Compose với DE, để trống cấu hình Accounts |
| Làm đăng nhập và CRUD tài khoản | Python 3.12 và PostgreSQL local |
| Chạy cả hai nhóm | Compose với DE và PostgreSQL có thể truy cập từ container |

### Báo cáo Analytics bằng Docker

Chạy từ **gốc repo**. Lệnh đầu tạo khóa lần đầu và dùng lại file nếu đã có.

```bash
(umask 077; test -e backend/.env.analytics || openssl rand -hex 32 | sed 's/^/ANALYTICS_API_KEY=/' > backend/.env.analytics)
docker compose -f dataengineer/docker-compose.yml up -d --build --wait
docker compose -f backend/docker-compose.yml up -d --build --wait
curl -fsS http://127.0.0.1:8000/health
curl -fsS 'http://127.0.0.1:8000/api/v1/analytics/regions?city=Shanghai&top_regions=1' | python3 -m json.tool
```

Mở [Swagger](http://127.0.0.1:8000/docs). Health trả `{"status":"ok"}`. Truy vấn regions cần các bảng Gold và trả `data.by_city` cùng những nhóm thống kê khác. Nếu health thành công mà báo cáo trả 503, kiểm tra kho dữ liệu và DE. [Hướng dẫn nạp dữ liệu DE](../dataengineer/README.md) · [Chẩn đoán kết nối](report/05%20-%20Kết%20nối%20và%20xử%20lý%20lỗi.md).

### Accounts bằng Python

Chạy từ **backend/**. Nếu chưa có môi trường ảo, làm bước cài dependency ở mục Kiểm thử. Chuẩn bị PostgreSQL và điền cấu hình trong `.env` theo hướng dẫn, rồi chạy factory bằng Python 3.12. Dùng cổng 8001 nếu Compose đã chiếm cổng 8000. [Hướng dẫn tạo bảng, seed và đăng nhập](report/08%20-%20Tài%20khoản%20và%20phân%20quyền.md).

```bash
.venv/bin/python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8001
```

Từ Terminal thứ hai, kiểm tra `curl -fsS http://127.0.0.1:8001/api/v1/health`. Để dùng Swagger trên cổng 8001 cho các thao tác ghi, thêm `http://127.0.0.1:8001` vào `ALLOWED_ORIGINS`.

### Cả Accounts và Analytics bằng Docker

Điền cấu hình PostgreSQL và JWT trong `backend/.env` rồi dùng hai lệnh Compose ở trên. Nếu PostgreSQL chạy trên host, `DB_DOCKER_HOST` mặc định là `host.docker.internal`. PostgreSQL phải chấp nhận kết nối từ container. Kiểm tra cả `/health` và `/api/v1/health`. [Cấu hình chạy chung](report/08%20-%20Tài%20khoản%20và%20phân%20quyền.md).

## 5. Kiểm thử

Chạy từ **backend/**. Nếu chưa có `.venv`, dùng Python 3.12 để tạo và cài dependency một lần.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest tests/test_controller_checks.py -v
```

Bộ mặc định bỏ qua PostgreSQL và DE thật khi chưa cấu hình `TEST_DATABASE_URL` hoặc `LIVE_DE`. Muốn chạy cả fixture tài khoản và bài tích hợp DE, dùng các lệnh riêng trong sổ tay. [Hướng dẫn kiểm thử](report/06%20-%20Kiểm%20thử%20và%20mở%20rộng.md) · [Mục lục Obsidian](report/01%20-%20Mục%20lục.md).

## 6. Xuất mẫu JSON trực tiếp từ Data Engineering

Tại thư mục `backend`, chọn một trong các lệnh sau.

```bash
python3 sample_de.py list
python3 sample_de.py all --city Shanghai
python3 sample_de.py logistics
python3 sample_de.py regions --city Shanghai
```

- `list` đọc OpenAPI và liệt kê phương thức cùng đường dẫn.
- `all` (mặc định) xuất mẫu 20 GET của FastAPI DE. Không chạy webhook, đồng bộ kho hay kích hoạt pipeline.
- `logistics` xuất riêng 8 báo cáo. Bộ lọc thành phố chỉ áp dụng cho nhóm này.
- Tên báo cáo đơn như `regions` in một JSON ra Terminal.

Mỗi lần xuất nhóm tạo thư mục mới dưới `de-samples/`. Mở `index.json` để tra đường dẫn ứng với mỗi file. Mảng bản ghi chỉ giữ phần tử đầu, danh sách tên cột được giữ nguyên. Mảng trống cho biết DE không trả bản ghi cho truy vấn này.

Để minh họa API cần tham số, script chọn bảng đầu từ danh sách schema, dùng khóa Parquet tương ứng để xem một dòng và chọn cột số đầu tiên để thống kê. Đây là mẫu dữ liệu thật, nên kiểm tra trước khi chia sẻ.

Từ thư mục `backend`, chạy `code de-samples/` để mở các mẫu trong VS Code. Git bỏ qua thư mục này để tránh đưa dữ liệu thật lên repo.
