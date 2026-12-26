# Kiến trúc và trách nhiệm

Ứng dụng tổ chức theo **Modular Monolith**. Các chức năng phân tích nằm trong module `analytics`, chạy chung một tiến trình FastAPI. Module áp dụng **Ports & Adapters** và nguyên tắc phụ thuộc của **Clean Architecture**. Lớp ứng dụng khai báo hợp đồng lấy báo cáo. Adapter triển khai hợp đồng đó bằng HTTPX.

```mermaid
flowchart LR
    UI[Giao diện] --> Router[Router]
    Router --> UseCase[GetReport]
    UseCase --> Port[AnalyticsGateway]
    Adapter[DEAnalyticsAdapter] -. triển khai .-> Port
    Adapter --> DE[DE FastAPI]
    DE --> DB[(DuckDB Gold)]
    Factory[create_app] -. khởi tạo .-> Adapter
    Factory -. cấp dependency .-> UseCase
```

| Thành phần | Trách nhiệm |
|---|---|
| [main.py](../app/main.py) | Application Factory tạo ứng dụng, khởi tạo một HTTP client cho vòng đời ứng dụng và truyền adapter vào GetReport qua Dependency Injection. |
| [application.py](../app/analytics/application.py) | Report liệt kê mã nghiệp vụ. AnalyticsGateway là Port. GetReport gọi Port để lấy kết quả có kiểu dữ liệu xác định. Module này chỉ dùng thư viện chuẩn Python. |
| [router.py](../app/analytics/router.py) | Khai báo các URL, tham số được phép và kiểu phản hồi. Loại bỏ bộ lọc bỏ trống trước khi gửi sang DE. |
| [adapter.py](../app/analytics/adapter.py) | Ánh xạ mã báo cáo sang đường dẫn cố định. ApiKeyAuth là Strategy thêm khóa dịch vụ. Adapter kiểm tra mã use_case rồi xác thực JSON theo schema. |
| [schemas.py](../app/analytics/schemas.py) | Các DTO Pydantic định nghĩa cấu trúc từng dòng và báo cáo. Validation alias ánh xạ tên trường DE sang tên công khai ngay khi đọc JSON. |
| [sample_de.py](../sample_de.py) | Công cụ độc lập để xem một phần tử đầu tiên của từng danh sách trong phản hồi DE. Backend trả đầy đủ các dòng DE cung cấp. |
| [Dockerfile](../Dockerfile) và [Compose](../docker-compose.yml) | Đóng gói ứng dụng, chạy bằng tài khoản không có quyền root, gắn mạng, kiểm tra tiến trình và chỉ mở cổng trên máy cục bộ. |

## Đọc sơ đồ theo hai thời điểm

**Khi khởi động**, `create_app` kiểm tra cấu hình. Trong vòng đời ứng dụng, FastAPI tạo một `AsyncClient`, dùng client đó để khởi tạo `DEAnalyticsAdapter` rồi truyền adapter vào `GetReport`. Đối tượng này được lưu ở `app.state.get_report` và dùng lại giữa các request. Khi ứng dụng dừng, client đóng các kết nối.

**Khi có request**, router chọn bộ lọc, loại báo cáo và schema. Mũi tên nét đứt trong sơ đồ trên biểu diễn quan hệ triển khai và khởi tạo. Sơ đồ dưới đây thể hiện thứ tự gọi thực tế của BE-19.

```mermaid
sequenceDiagram
    participant U as Giao diện
    participant R as Router
    participant G as GetReport
    participant A as Adapter
    participant D as DE
    U->>R: GET regions với top_regions=1
    R->>R: Kiểm tra RegionFilter
    alt Tham số sai
        R-->>U: 422
    else Tham số hợp lệ
        R->>G: execute với REGIONS và Regions
        G->>A: fetch
        A->>D: GET logistics/regions với X-API-Key
        D-->>A: JSON của BE-19
        A->>A: Kiểm tra use_case và schema
        A-->>G: Regions
        G-->>R: Regions
        R-->>U: 200 và data
    end
```

## Vì sao chia như vậy?

- **Port** là chữ ký `fetch(report, params, schema)` trong `AnalyticsGateway`. Lớp ứng dụng dùng hợp đồng này mà không cần biết hostname hoặc header HTTP. `Protocol` cho phép thay adapter bằng một đối tượng có cùng phương thức trong kiểm thử.
- **Adapter** hiểu giao thức DE. Khi đường dẫn nội bộ đổi nhưng JSON vẫn giữ nguyên, kiểm tra bảng `PATHS` ở adapter trước. URL do người dùng nhập không được dùng làm đích gọi HTTP.
- **Strategy** nằm ở `ApiKeyAuth`. Khi thay cơ chế xác thực dịch vụ, thay đối tượng xác thực được cấp cho HTTPX. Các route tiếp tục nhận cùng bộ lọc.
- **DTO** mô tả dữ liệu đi qua ranh giới ứng dụng. BE-21 và BE-22 dùng chung `Duration` vì có cùng cấu trúc. Adapter vẫn kiểm tra mã báo cáo để tránh trả nhầm kết quả giao hàng cho yêu cầu lấy hàng.

> [!example] Tìm đúng nơi cần sửa
> Muốn tăng giới hạn của `top_regions` thì kiểm tra cả `RegionFilter` và giới hạn ở DE. Muốn đổi tên trường trả về cho giao diện thì xem [[03 - Ánh xạ dữ liệu và thiết kế schema]]. Muốn đổi khóa thì làm theo [[04 - Kết nối và xử lý lỗi]].

## Demo · Theo dấu yêu cầu từ giao diện tới DE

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

[Mục lục](00%20-%20Mục%20lục.md)  |  Tiếp · [Danh mục API](02%20-%20Danh%20mục%20và%20hướng%20dẫn%20API.md)
