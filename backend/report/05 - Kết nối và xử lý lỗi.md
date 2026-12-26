# Kết nối và xử lý lỗi

## Phân biệt địa chỉ trên máy và trong Docker

```mermaid
flowchart TD
    U["Trình duyệt trên máy"] -->|"127.0.0.1:8000"| B["Backend"]
    S["sample_de.py trên máy"] -->|"127.0.0.1:8080"| D["DE FastAPI"]
    B -->|"vasha-analytics · de-fastapi:8080"| D
    D --> W["DuckDB · warehouse.duckdb"]
    D --> M["MinIO"]
    D --> P["Prefect"]
```

Trong container Backend, `127.0.0.1` trỏ về chính container đó. Vì vậy cấu hình `DE_BASE_URL` dùng `http://de-fastapi:8080`. Từ Terminal trên máy, dùng cổng đã publish trên `127.0.0.1`. Script lấy mẫu đi thẳng tới DE nên hữu ích để kiểm tra hai phía độc lập.

## Khởi động trên máy phát triển

1. Mở Terminal tại `backend/`. Chạy `git rev-parse --show-toplevel` để xác nhận bạn đang ở repo thật.
2. Kiểm tra khóa bằng lệnh dưới. Nếu thiếu, xem [hướng dẫn tạo khóa](../README.md). Không in khóa lên màn hình hoặc ghi vào báo cáo.

```bash
test -s .env.analytics && echo 'Đã có file cấu hình khóa'
```

3. Sau khi đã có khóa, khởi động DE trước để Compose tạo mạng dùng chung. Trên máy mới, xem [hướng dẫn nạp dữ liệu](../../dataengineer/README.md) để tạo bảng Gold.

```bash
docker compose -f ../dataengineer/docker-compose.yml up -d --build --wait
docker compose up -d --build --wait
```

4. Kiểm tra lần lượt tiến trình Backend, kết nối của DE và truy vấn thật.

```bash
curl -i http://127.0.0.1:8000/health
curl -i http://127.0.0.1:8080/health
curl -i 'http://127.0.0.1:8000/api/v1/analytics/regions?city=Shanghai&top_regions=1'
```

Hai lệnh đầu có thể thành công ngay cả khi chưa có bảng Gold. Lệnh cuối cần trả HTTP 200 cùng trường `data`. Với kho có dữ liệu Shanghai, kiểm tra thêm `data.by_city` có dòng hay không.

## Xác thực giữa dịch vụ

Backend và DE đọc cùng khóa ANALYTICS_API_KEY từ file cục bộ được Git bỏ qua. Backend tự thêm X-API-Key khi gọi DE trên mạng Docker vasha-analytics. Trình duyệt chỉ gọi Backend. Khóa này xác thực dịch vụ. Các endpoint tài khoản dùng cookie riêng. Các route Analytics hiện chưa kiểm tra cookie đó. Cấu hình HTTP hiện dành cho máy phát triển. Khi triển khai ra ngoài cần TLS, phân quyền và quản lý khóa riêng.

## Xác định lỗi từ nơi gọi

```mermaid
flowchart TD
    A["Gọi API Backend"] --> B{"Nhận được phản hồi?"}
    B -->|Không| C["Kiểm tra container và cổng 8000"]
    B -->|Có| D{"HTTP status"}
    D -->|200| E["Kiểm tra bộ lọc nếu mảng rỗng"]
    D -->|422| F["Đọc detail và sửa tham số"]
    D -->|502| G["Đối chiếu log DE và schema"]
    D -->|503| H["Kiểm tra mạng và bảng Gold"]
    D -->|504| I["Kiểm tra thời gian truy vấn"]
```

| HTTP | Diễn giải và bước kiểm tra |
|---|---|
| 422 | Bộ lọc không hợp lệ hoặc không thuộc endpoint. Kiểm tra tên trường, ngày và giới hạn. |
| 502 | DE trả mã báo cáo khác, sai schema hoặc lỗi HTTP khác 503. Nếu DE trả 401, kiểm tra hai container đã nạp cùng khóa chưa. |
| 503 | Không kết nối được tới DE hoặc kho chưa sẵn sàng. Kiểm tra mạng và bảng Gold. |
| 504 | Kết nối hoặc chờ phản hồi quá hạn. Kiểm tra tải truy vấn DE. |

GET /health chỉ kiểm tra tiến trình. Để xác nhận luồng dữ liệu, gọi một API thống kê. HTTPX giới hạn kết nối 2 giây, chờ đọc 10 giây mỗi lần và thử lại một lần với lỗi kết nối.

## Khoanh vùng lỗi 502

```bash
docker compose ps
docker compose logs --tail 40 api
docker compose -f ../dataengineer/docker-compose.yml logs --tail 40 fastapi
python3 sample_de.py regions --city Shanghai
```

- Nếu script nhận 401, kiểm tra xem DE đã nạp khóa cùng phiên bản với file hiện tại chưa. Sau khi thay khóa, cần tạo lại container để nạp môi trường mới. Chỉ thực hiện khi DE không chạy tác vụ nạp dữ liệu.
- Nếu script trả JSON nhưng Backend báo 502, đối chiếu `use_case`, kiểu và các trường bắt buộc với [[04 - Ánh xạ dữ liệu và thiết kế schema]]. Script chỉ giữ một dòng mỗi mảng. Lỗi có thể nằm ở dòng tiếp theo.
- Nếu log DE không ghi nhận request từ Backend, kiểm tra hai container có cùng mạng `vasha-analytics` và đúng tên host không.

> [!warning] Phạm vi khóa
> Gọi trực tiếp API logistics trên cổng 8080 mà thiếu khóa sẽ nhận 401. Gọi qua cổng 8000 không cần truyền khóa DE. Không chia sẻ nội dung file khóa hoặc kết quả lệnh hiển thị toàn bộ biến môi trường.

## Demo · Vì sao cùng truy vấn lại trả 401 và 200?

Gọi lần lượt hai cổng từ máy đang chạy Docker. Không thêm khóa vào hai lệnh này.

```bash
curl -sS -o /dev/null -w 'DE %{http_code}\n' 'http://127.0.0.1:8080/api/v1/logistics/regions?city=Shanghai'
curl -sS -o /dev/null -w 'Backend %{http_code}\n' 'http://127.0.0.1:8000/api/v1/analytics/regions?city=Shanghai'
```

Kỳ vọng `DE 401` và `Backend 200`. Yêu cầu đầu đi trực tiếp tới DE và không mang khóa. Yêu cầu thứ hai đi qua Backend, nơi `ApiKeyAuth` gắn khóa trước khi gọi DE. Đây là kiểm tra xác thực giữa hai dịch vụ. Bài này không kiểm tra đăng nhập của người dùng.

Nếu lần đầu trả 200, hãy kiểm tra cấu hình bảo vệ route logistics. Nếu lần sau trả 502, xem mục khoanh vùng lỗi bên trên.

---

[Mục lục](01%20-%20Mục%20lục.md)  |  Trước · [Đọc kết quả và thiết kế schema](04%20-%20Ánh%20xạ%20dữ%20liệu%20và%20thiết%20kế%20schema.md)  |  Tiếp · [Kiểm thử và mở rộng](06%20-%20Kiểm%20thử%20và%20mở%20rộng.md)
