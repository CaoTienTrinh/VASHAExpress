# Kiến trúc và trách nhiệm của Backend VASHAExpress

Backend là một **Modular Monolith**. Một ứng dụng FastAPI phục vụ hai nhóm nghiệp vụ. **Accounts** quản lý tài khoản và quyền truy cập trên PostgreSQL. **Analytics** đọc báo cáo giao nhận qua API của Data Engineering (DE). Hai nhóm có vòng đời dữ liệu khác nhau nên dùng hai cách truy cập dữ liệu khác nhau.

## 1. Bản đồ hệ thống

```mermaid
flowchart TD
    UI["Giao diện hoặc Swagger"] --> B["Backend FastAPI · cổng 8000"]
    subgraph Backend
        B --> A["Accounts · auth, users, roles, permissions"]
        B --> L["Analytics · 8 báo cáo"]
        A --> S["Service và quy tắc quản trị"]
        S --> R["SqlAccountRepository"]
        L --> G["GetReport"]
        G --> D["DEAnalyticsAdapter"]
    end
    R -->|"SQLAlchemy Session"| PG[("PostgreSQL")]
    D -->|"HTTP GET và X-API-Key"| DE["DE FastAPI · cổng 8080"]
    DE --> W[("DuckDB · bảng Gold")]
```

Đọc từ trên xuống theo đường đi của một yêu cầu. Khi người quản trị đổi vai trò, Accounts ghi thay đổi vào PostgreSQL. Khi người dùng xem thống kê khu vực, Analytics gửi yêu cầu đọc tới DE. Backend không mở tệp DuckDB và không sao chép dữ liệu Gold sang PostgreSQL.

**Quyền truy cập cần phân biệt.** Accounts kiểm tra cookie và quyền cho các thao tác được bảo vệ. Khóa DE xác thực kết nối giữa hai dịch vụ. Hiện các route Analytics chưa yêu cầu người dùng đăng nhập, kể cả khi chạy chung với Accounts.

## 2. Ứng dụng được ghép lại như thế nào?

[app/main.py](../app/main.py) là nơi khởi tạo ứng dụng và nối các thành phần. Hàm `create_app()` chọn các router theo cấu hình khi khởi động.

| Chế độ | Cấu hình cần có | Cách nhận biết |
|---|---|---|
| Chỉ Accounts | Các trường `DB_*` hoặc `DATABASE_URL`, kèm `JWT_SECRET`, không truyền hai biến DE | Có `/api/v1/health` và các route tài khoản |
| Chỉ Analytics | `DE_BASE_URL`, `ANALYTICS_API_KEY` và không khai báo biến tài khoản | Có `/health` và `/api/v1/analytics/*` |
| Chạy chung | Đủ cấu hình của cả hai nhóm | Swagger có cả hai nhóm và hai endpoint health |

Cấu hình Compose hiện nạp khóa từ `.env.analytics`, đặt địa chỉ DE và đọc thêm `.env` nếu có. Khi chạy trực tiếp bằng Uvicorn, hai biến DE phải có trong môi trường của tiến trình. Để DB_USERNAME, DB_PASSWORD, JWT_SECRET và DATABASE_URL trống khi chỉ chạy Analytics. Không khai báo dở cấu hình Accounts vì ứng dụng có thể chọn nhánh khởi tạo rồi dừng do thiếu cấu hình.

- **Vòng đời ứng dụng.** Analytics dùng lại một HTTPX AsyncClient cho các truy vấn. Khi tắt ứng dụng, client đóng các kết nối. Khi bật Accounts, ứng dụng đăng ký thêm middleware, CORS và các hàm xử lý lỗi ở cấp FastAPI.
- **Vòng đời yêu cầu.** Accounts cấp một Session thông qua dependency của FastAPI. Xác thực và xử lý nghiệp vụ dùng chung repository trong request. Khi request kết thúc, Session được đóng.

## 3. Cách các module phụ thuộc nhau

```mermaid
flowchart LR
    subgraph Accounts
        S["Service"] --> P["AccountRepository"]
        R["SqlAccountRepository"] -.-> P
    end
    subgraph Analytics
        U["GetReport"] --> G["AnalyticsGateway"]
        A["DEAnalyticsAdapter"] -.-> G
    end
```

Mũi tên liền chỉ hợp đồng mà nghiệp vụ sử dụng. Nét đứt chỉ lớp triển khai hợp đồng. Ví dụ, service gọi `repo.lock_user()`. Trong ứng dụng thật, đối tượng nhận lời gọi là `SqlAccountRepository`. Khi kiểm thử quy tắc tự khóa tài khoản, một đối tượng giả có cùng phương thức có thể thay thế nó.

| Mẫu thiết kế | Vị trí | Quyết định được tách riêng |
|---|---|---|
| Application Factory | [create_app](../app/main.py) | Chọn module, cấu hình client và vòng đời dịch vụ |
| Dependency Injection | [deps.py](../app/accounts/api/deps.py), [main.py](../app/main.py) | Cấp repository cho request và cấp adapter cho GetReport |
| Service Layer | [user_service.py](../app/accounts/application/user_service.py) | Quy tắc nghiệp vụ và thời điểm commit |
| Repository | [ports.py](../app/accounts/ports.py), [repository.py](../app/accounts/repository.py) | Hợp đồng lưu trữ, câu SQL, khóa dòng và truy vấn phân trang |
| Gateway và Adapter | [application.py](../app/analytics/application.py), [adapter.py](../app/analytics/adapter.py) | Chuyển mã báo cáo thành yêu cầu HTTP tới DE |
| Strategy | [ApiKeyAuth](../app/analytics/adapter.py) | Gắn khóa dịch vụ vào request do HTTPX gửi |
| DTO | [schemas.py](../app/analytics/schemas.py) | Kiểm tra kiểu và ánh xạ trường JSON trước khi trả về |

Kiến trúc áp dụng Ports & Adapters ở ranh giới lưu trữ và kết nối dịch vụ. Accounts vẫn sử dụng đối tượng ORM và DTO Pydantic trong service. Thay PostgreSQL bằng một hệ lưu trữ khác có thể đòi hỏi thay đổi mô hình và cơ chế khóa.

## 4. Luồng ghi của Accounts

Ví dụ quản trị viên yêu cầu vô hiệu hóa một tài khoản qua `PATCH /api/v1/users/{user_id}/status`. Sơ đồ minh họa hai nhánh sau khi đã xác thực người gọi và kiểm tra quyền ban đầu.

```mermaid
sequenceDiagram
    participant R as Router
    participant S as User service
    participant P as Repository
    participant D as PostgreSQL
    R->>S: set_status với is_active=false
    S->>P: lock_admin
    P->>D: Khóa giao dịch và đọc lại thông tin quản trị
    D-->>P: Trạng thái và quyền mới nhất
    P-->>S: Người thao tác đã được cập nhật
    S->>S: Kiểm tra lại quyền
    S->>P: lock_user
    P->>D: Khóa dòng tài khoản đích
    P-->>S: Tài khoản đích
    alt Người thao tác tự khóa mình
        S-->>R: ForbiddenError · 403
    else Được phép vô hiệu hóa
        S->>P: Thu hồi refresh token và commit
        P->>D: Ghi trạng thái và token trong cùng giao dịch
        S-->>R: Thành công
    end
```

Khóa quản trị giúp các thao tác cạnh tranh được xử lý lần lượt. Sau khi lấy khóa, service kiểm tra lại quyền để tránh sử dụng thông tin đã cũ. Repository khóa dòng người dùng trước khi đổi trạng thái để phối hợp với luồng đăng nhập. Nếu yêu cầu bị từ chối trước commit, việc đóng Session hủy giao dịch còn mở.

## 5. Luồng đọc của Analytics

```mermaid
sequenceDiagram
    participant UI as Giao diện
    participant R as Router
    participant U as GetReport
    participant A as Adapter
    participant D as Data Engineering
    UI->>R: GET regions với top_regions
    alt top_regions ngoài khoảng 1 đến 200
        R-->>UI: 422
    else Bộ lọc hợp lệ
        R->>U: execute với BE-19 và Regions
        U->>A: fetch
        A->>D: GET logistics/regions kèm khóa
        D-->>A: JSON
        alt Sai mã báo cáo hoặc sai schema
            A-->>U: InvalidReport
            U-->>R: Chuyển lỗi tới FastAPI
            R-->>UI: 502
        else Hợp đồng hợp lệ
            A-->>U: Regions
            U-->>R: Kết quả đã kiểm tra
            R-->>UI: 200 và data
        end
    end
```

BE-19 dùng `RegionFilter` ở [router.py](../app/analytics/router.py). Adapter kiểm tra `use_case` rồi đọc JSON theo schema. Giao diện nhận `data.by_city[0].total_tasks` thay cho `by_city[0].task_count` từ DE. Nếu danh sách trống, giao diện cần kiểm tra độ dài trước khi lấy dòng đầu.

## 6. Phân biệt SQL, kết nối và dữ liệu khởi tạo

| Thành phần | Khi nào chạy | Trách nhiệm |
|---|---|---|
| [database/scripts](../database/scripts/) | Khi chuẩn bị database | Hai file SQL định nghĩa năm bảng tài khoản và hai bảng đơn hàng |
| [scripts/apply_schema.py](../scripts/apply_schema.py) | Khi người vận hành chạy lệnh | Thực thi lần lượt các file SQL |
| [scripts/seed_accounts.py](../scripts/seed_accounts.py) | Sau khi có bảng tài khoản | Khởi tạo vai trò, quyền và Admin |
| [app/persistence/session.py](../app/persistence/session.py) | Khi Accounts hoạt động | Tạo engine, cấp và đóng Session |
| [app/accounts/models](../app/accounts/models/) | Khi thao tác qua ORM | Ánh xạ năm bảng tài khoản sang lớp Python |

Cấu trúc mới thay `app/db/session.py` bằng `app/persistence/session.py` và chuyển lệnh seed sang `python -m scripts.seed_accounts`. Backend không tự chạy SQL hoặc seed khi khởi động. Các câu lệnh tạo bảng hiện có dùng `IF NOT EXISTS`, vì vậy sửa định nghĩa trong file SQL không tự cập nhật bảng đã tồn tại.

## 7. Demo · Kiểm tra quy tắc quản trị mà không ghi database

Chạy từ thư mục `backend/` sau khi build image. Bài test dùng repository giả lập.

```bash
docker run --rm -v "$PWD/tests:/service/tests:ro" vasha-backend-api python -m unittest discover -s tests -p test_account_services.py -v
```

Mở [test_account_services.py](../tests/test_account_services.py) và đối chiếu hai kết quả. Với 21 người dùng và 10 dòng mỗi trang, service tính được 3 trang. Khi Admin tự vô hiệu hóa mình, service phải từ chối trước khi gọi thu hồi token và commit. Kết quả mong đợi là hai bài test thành công.

## 8. Demo · Theo dấu yêu cầu từ giao diện tới DE

Chạy từ thư mục `backend/`. Hai lệnh đầu gửi truy vấn nhưng bỏ qua phần JSON dài. Lệnh tiếp theo tạo báo cáo từ log Docker của Backend và DE, rồi mở bằng trình duyệt mặc định trên Ubuntu.

```bash
curl -sS -o /dev/null 'http://127.0.0.1:8000/api/v1/analytics/regions?city=Shanghai&top_regions=1'
curl -sS -o /dev/null 'http://127.0.0.1:8000/api/v1/analytics/regions?city=Shanghai&top_regions=201'
python3 export_logs.py && xdg-open .local-storage/nhat-ky-api.html
```

1. Gõ `regions` vào ô tìm kiếm và chọn **Backend**. Dòng có `top_regions=1` trả 200 màu xanh. Dòng có `top_regions=201` trả 422 màu đỏ do giới hạn tối đa là 200.
2. Chọn **Lỗi** để chỉ xem truy vấn thất bại. Đối chiếu nhánh tham số sai trên sơ đồ tuần tự.
3. Chọn **DE**, đặt lại **Mọi trạng thái** và xóa từ tìm kiếm để xem các dòng Docker ghi nhận. Một số cấu hình chỉ ghi log khởi động. Thiếu dòng truy cập DE không đủ để kết luận yêu cầu có đến DE hay không.

> [!tip] Cập nhật báo cáo
> Chạy lại `python3 export_logs.py` rồi tải lại trang. File lưu 1.000 dòng gần nhất mỗi dịch vụ theo mặc định. Dùng `python3 export_logs.py --tail 3000` nếu cần xem xa hơn. Báo cáo nằm trong thư mục cục bộ được Git bỏ qua. Kiểm tra nội dung log trước khi chia sẻ.

---

[Mục lục](01%20-%20Mục%20lục.md)  |  Tiếp · [Danh mục API](03%20-%20Danh%20mục%20và%20hướng%20dẫn%20API.md)
