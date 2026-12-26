# Kiến trúc kết nối Backend và Data Engineering

**Backend gọi Data Engineering (DE) qua REST API đồng bộ trên mạng Docker nội bộ.** Mỗi truy vấn thống kê cần phản hồi từ DE trước khi Backend trả kết quả. DE quản lý DuckDB, còn Backend chịu trách nhiệm về hợp đồng dữ liệu mà giao diện sử dụng.

Bài này dùng BE-19 để trả lời ba câu hỏi. Hai container tìm thấy nhau thế nào? DE nhận diện Backend bằng gì? Một dòng trong bảng Gold đi tới giao diện qua những bước nào?

## 1. Ranh giới hệ thống

```mermaid
flowchart TD
    UI["Giao diện hoặc Swagger"] -->|"GET · cổng 8000"| BE
    subgraph shared["Mạng Docker vasha-analytics"]
        BE["Backend · api"] -->|"HTTP GET + X-API-Key"| DE["DE · de-fastapi:8080"]
    end
    DE -->|"SQL chỉ đọc"| Gold["DuckDB · gold.region_performance"]
    subgraph ingest["Luồng nạp dữ liệu"]
        CSV["LaDe CSV"] --> Flow["Luồng xử lý do Prefect điều phối"]
        Flow --> Store["MinIO · tệp Parquet"]
        Flow --> Tables["DuckDB · Bronze và Silver"]
    end
    Tables -->|"Tổng hợp trước"| Gold
    Sample["sample_de.py trên máy"] -.->|"Kiểm tra trực tiếp · cổng 8080"| DE
```

**Luồng nạp** chuẩn bị bảng Gold trước khi người dùng mở báo cáo. **Luồng đọc** chỉ truy vấn kết quả đã tổng hợp. Gọi lại BE-19 không chạy lại pipeline. Nếu DE chưa cập nhật Gold, tải lại giao diện vẫn có thể cho ra số liệu cũ.

Backend không cần mật khẩu MinIO, đường dẫn tệp DuckDB hay thông tin điều phối Prefect để đọc BE-19. Nếu DE đổi cách lưu trữ nhưng giữ nguyên hợp đồng HTTP, mã giao diện vẫn có thể dùng cùng endpoint.

> [!note] Phạm vi tích hợp
> Backend công khai 8 báo cáo logistics từ BE-18 đến BE-25. Công cụ lấy mẫu gọi trực tiếp 20 API GET của DE, gồm cả truy vấn schema và chất lượng dữ liệu. Một file JSON mẫu không đồng nghĩa với việc Backend đã có route tương ứng.

## 2. Hai dự án Compose kết nối thế nào?

Mỗi dự án có mạng mặc định riêng. Hai API cùng tham gia mạng thứ hai tên **vasha-analytics**. Docker phân giải tên container trên mạng này, nên Backend không phải lưu địa chỉ IP có thể thay đổi khi tạo lại container.

| Cấu hình | Bên DE | Bên Backend |
|---|---|---|
| Service trong Compose | `fastapi` | `api` |
| Mạng dùng chung | Tạo `vasha-analytics` với `internal: true` | Tham gia mạng đã tồn tại với `external: true` |
| Nguồn khóa | `../backend/.env.analytics` | `.env.analytics` |
| Địa chỉ trên máy phát triển | `127.0.0.1:8080` | `127.0.0.1:8000` |

Ở đây `external: true` có nghĩa Compose của Backend dùng mạng do dự án khác quản lý. Tùy chọn này không mở API ra Internet. Hai cổng trên máy được publish riêng lên địa chỉ loopback.

**Chọn địa chỉ theo nơi chạy lệnh.** Trong container Backend, `localhost` là chính Backend. Vì vậy [Compose Backend](../docker-compose.yml) đặt `DE_BASE_URL=http://de-fastapi:8080`. Nếu chạy Python trực tiếp trên máy, dùng `http://127.0.0.1:8080` để đến cổng mà [Compose DE](../../dataengineer/docker-compose.yml) đã publish.

## 3. Khởi tạo kết nối và xác thực

```mermaid
flowchart TD
    F["backend/.env.analytics"] -->|"env_file"| B["Backend đọc ANALYTICS_API_KEY"]
    F -->|"env_file"| D["DE đọc ANALYTICS_API_KEY"]
    B --> C["create_app tạo HTTPX AsyncClient"]
    C --> A["ApiKeyAuth gắn X-API-Key cho từng request"]
    A --> V{"DE kiểm tra khóa"}
    D --> V
    V -->|"Thiếu hoặc sai"| X["DE trả 401"]
    V -->|"Đúng"| Y["Thực thi truy vấn logistics"]
```

1. Khi tạo container, Compose nạp biến môi trường từ cùng một file. Hai bên kiểm tra khóa gồm 64 ký tự hex viết thường. Đúng định dạng chưa bảo đảm hai giá trị giống nhau.
2. [create_app](../app/main.py) tạo một HTTP client dùng chung trong vòng đời ứng dụng để tái sử dụng kết nối. Client không tự theo redirect. Nó giới hạn thời gian kết nối 2 giây, thời gian chờ đọc 10 giây mỗi lượt và thử lại một lần khi lỗi thiết lập kết nối.
3. [ApiKeyAuth](../app/analytics/adapter.py) thêm header khi gửi yêu cầu. [authorize_analytics](../../dataengineer/src/api/main.py) so sánh khóa bằng `secrets.compare_digest` trước khi chạy route logistics.
4. Khi đổi khóa, cần tạo lại cả hai container API để chúng nhận giá trị mới. Không gửi khóa cho trình duyệt, không ghi khóa vào log và không dùng khóa webhook thay thế.

Đây là xác thực giữa dịch vụ trong môi trường phát triển. Module Accounts hỗ trợ đăng nhập bằng cookie, nhưng 8 route Analytics hiện chưa yêu cầu phiên đăng nhập. Trước khi mở truy cập từ bên ngoài cần bổ sung kiểm soát quyền truy cập và bảo vệ đường truyền bằng TLS.

## 4. Theo dấu BE-19 từ request đến JSON

```mermaid
sequenceDiagram
    participant UI as Giao diện
    participant B as Backend
    participant A as DEAnalyticsAdapter
    participant D as DE FastAPI
    participant W as DuckDB
    UI->>B: GET /api/v1/analytics/regions
    B->>B: RegionFilter kiểm tra city và top_regions
    B->>A: GetReport.execute gọi fetch
    A->>D: GET /api/v1/logistics/regions kèm khóa
    alt Khóa sai
        D-->>A: 401
        A-->>B: InvalidReport
        B-->>UI: 502 ANALYTICS_BAD_RESPONSE
    else Khóa đúng và kho sẵn sàng
        D->>W: Truy vấn gold.region_performance
        W-->>D: Thành phố, khu vực và loại địa điểm
        D-->>A: JSON với use_case BE-19
        A->>A: Đối chiếu mã và kiểm tra kiểu
        A-->>B: Regions
        B-->>UI: 200 với data
    end
```

| Điểm kiểm tra | Ví dụ với Shanghai | Mã nguồn |
|---|---|---|
| Router | Nhận `city=Shanghai&top_regions=1`, bổ sung mặc định `task_type=all`. Giới hạn 201 sẽ bị chặn bằng 422 ngay tại đây. | [router.py](../app/analytics/router.py) |
| Use case và Port | `GetReport` chuyển mã `Report.REGIONS`, bộ lọc và schema `Regions` sang phương thức `fetch` của `AnalyticsGateway`. | [application.py](../app/analytics/application.py) |
| Adapter | Tra `PATHS` để chọn đường dẫn cố định. Chỉ nhận kết quả có `use_case` bằng `BE-19`. | [adapter.py](../app/analytics/adapter.py) |
| DE | Tổng hợp ba nhóm từ bảng Gold. Giới hạn một dòng chỉ tác động đến danh sách xếp hạng vùng. | [logistics.py](../../dataengineer/src/api/logistics.py) |
| DTO | `by_city[0].task_count` của DE trở thành `data.by_city[0].total_tasks` trong phản hồi Backend. | [schemas.py](../app/analytics/schemas.py) |

## 5. Demo kiểm chứng từng lớp

Chạy các lệnh từ thư mục `backend/`. Máy mới cần [tạo khóa một lần](../README.md) và [nạp bảng Gold](../../dataengineer/README.md). Nếu hai dịch vụ đã chạy, bắt đầu từ bước 2.

### Bước 1 · Khởi động theo thứ tự

```bash
docker compose -f ../dataengineer/docker-compose.yml up -d --build --wait
docker compose up -d --build --wait
```

DE tạo mạng trước. Backend chỉ có thể tham gia khi mạng đã tồn tại.

### Bước 2 · Kiểm tra kết nối từ chính container Backend

```bash
docker network inspect vasha-analytics --format '{{range .Containers}}{{println .Name}}{{end}}'
docker compose exec -T api python - <<'PY'
import os
import httpx

base = os.environ["DE_BASE_URL"]
with httpx.Client(base_url=base, timeout=10, trust_env=False) as client:
    print("Health:", client.get("/health").status_code)
    path = "/api/v1/logistics/regions"
    print("Không khóa:", client.get(path).status_code)
    result = client.get(path, params={"city": "Shanghai", "top_regions": 1},
                        headers={"X-API-Key": os.environ["ANALYTICS_API_KEY"]})
    result.raise_for_status()
    print("Có khóa:", result.status_code, result.json()["use_case"])
PY
```

Danh sách mạng cần có cả hai container. Ba kết quả mong đợi lần lượt là **200**, **401**, **200 BE-19**. Mốc đầu cho biết container gọi được DE. Mốc thứ hai kiểm tra việc từ chối truy cập thiếu khóa. Mốc cuối chứng minh khóa có hiệu lực và DE đọc được báo cáo.

### Bước 3 · Kiểm tra qua đường đi của giao diện

```bash
curl -fsS 'http://127.0.0.1:8000/api/v1/analytics/regions?city=Shanghai&top_regions=1' | python3 -m json.tool
```

Tìm `data.by_city`, `data.top_regions` và `data.by_aoi_type`. Nếu bước 2 thành công nhưng bước 3 trả 502, đối chiếu mã và kiểu dữ liệu theo [[04 - Ánh xạ dữ liệu và thiết kế schema]]. Nếu cả hai bước đều thất bại, kiểm tra [[05 - Kết nối và xử lý lỗi]].

## 6. Khi tích hợp thêm một báo cáo

Xác nhận endpoint GET trên [Swagger DE](http://127.0.0.1:8080/docs). Chạy `python3 sample_de.py all`, mở thư mục mới nhất trong `de-samples/` và đọc `index.json`. Đối chiếu cả dữ liệu có dòng và trường hợp rỗng trước khi xác định kiểu.

Nếu báo cáo mới có cùng quy ước mã nghiệp vụ, thêm mã vào Report, thêm đường dẫn vào PATHS, khai báo schema và bộ lọc, rồi đăng ký route. Nếu API trả cấu trúc khác, chẳng hạn `/warehouse/tables` không có `use_case`, hãy viết adapter phù hợp với hợp đồng đó. Giữ kiểm tra mã cho các báo cáo logistics để tránh trả nhầm dữ liệu.

---

[Mục lục](01%20-%20Mục%20lục.md) · [Kiểm thử](06%20-%20Kiểm%20thử%20và%20mở%20rộng.md) · [Xử lý lỗi](05%20-%20Kết%20nối%20và%20xử%20lý%20lỗi.md)
