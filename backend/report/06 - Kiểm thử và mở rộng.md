# Kiểm thử và mở rộng

## Chọn bài kiểm thử

```mermaid
flowchart TD
    A["Đã sửa mã"] --> B["Chạy kiểm thử giả lập"]
    B --> C{"Có lỗi?"}
    C -->|Có| D["Sửa mapping hoặc bộ lọc"]
    D --> B
    C -->|Không| E["Chạy với DE và kho Shanghai"]
    E --> F{"Đủ dữ liệu mong đợi?"}
    F -->|Không| G["Đối chiếu mẫu DE và schema"]
    F -->|Có| H["Kiểm tra Swagger và cập nhật tài liệu"]
```

[Kiểm thử khu vực](../tests/test_regions.py) kiểm tra khóa, mapping, timeout và lỗi phản hồi. [Kiểm thử toàn module](../tests/test_analytics.py) kiểm tra tham số, dữ liệu nhiều dòng, sai mã báo cáo và kết nối thật.

## Chạy thử từ thư mục backend

### Kiểm thử không cần dữ liệu thật

```bash
docker compose build api
docker run --rm -v "$PWD/tests:/service/tests:ro" vasha-backend-api python -m unittest discover -s tests -v
```

Docker đóng gói mã ứng dụng lúc build. Nếu đã sửa Python, hãy build lại để tránh chạy bản cũ. Thư mục tests được gắn chỉ đọc. HTTPX MockTransport trả dữ liệu giả lập nên có thể chủ động tạo timeout, lỗi schema và trường hợp khóa sai.

Kết quả dự kiến với bộ test hiện tại là 11 bài thành công và 1 bài tích hợp Analytics được bỏ qua khi chạy bằng unittest. Dòng `skipped` cho biết chưa bật `LIVE_DE`.

### Kiểm thử với kho đang chạy

Sau khi hoàn thành [[05 - Kết nối và xử lý lỗi]], chạy lệnh sau. Lệnh tạo container thử tạm thời, gửi GET tới DE và xóa container thử khi kết thúc.

```bash
docker compose run --rm --no-deps -T -e LIVE_DE=1 -v "$PWD/tests:/service/tests:ro" api python -m unittest discover -s tests -v
```

Bài tích hợp chạy 8 endpoint với 3 đầu vào, tổng cộng 24 lượt truy vấn. Mỗi lượt kiểm tra HTTP 200 và một danh sách đại diện cho báo cáo.

| Đầu vào | Kỳ vọng | Điều cần kiểm tra nếu thất bại |
|---|---|---|
| Không truyền city | Danh sách có dữ liệu | Bảng Gold đã được tạo chưa? |
| Shanghai | Danh sách có dữ liệu | Đã nạp dữ liệu của Shanghai chưa? |
| UnknownCity | Danh sách rỗng | Bộ lọc có được truyền tới DE không? |

Các bài này kiểm tra hợp đồng HTTP và hình dạng dữ liệu. Muốn xác minh giá trị thống kê, cần thêm dữ liệu kiểm thử có kết quả tính trước và so sánh từng chỉ số.

## Ví dụ sửa một trường dữ liệu

Giả sử DE đổi tên `task_count`. Trước hết xác định những báo cáo nào thay đổi bằng `sample_de.py`. Nếu chỉ một báo cáo đổi tên, tránh sửa lớp `TaskMetrics` dùng chung cho tất cả. Bổ sung schema riêng cho dòng bị ảnh hưởng, giữ `total_tasks` trên giao diện và thêm test với hai dòng dữ liệu khác nhau. Sau đó chạy cả hai nhóm kiểm thử.

## Thêm báo cáo mới

Khi thêm báo cáo, khai báo mã trong Report, thêm đường dẫn vào PATHS, định nghĩa DTO trong schemas.py và khai báo route cùng bộ lọc. Bổ sung tình huống thành công, rỗng và sai hợp đồng vào tests. Kiểm tra lại schema công khai trong Swagger trước khi tích hợp giao diện.

## Demo · Phát hiện báo cáo bị trả nhầm

Sau khi build image, chạy riêng bài kiểm thử sau từ `backend/`. Bài này dùng dữ liệu giả lập nên không cần thay đổi kho thật.

```bash
docker run --rm -v "$PWD/tests:/service/tests:ro" vasha-backend-api python -m unittest discover -s tests -p 'test_analytics.py' -k wrong_report -v
```

1. Mở [test_analytics.py](../tests/test_analytics.py) và tìm `test_wrong_report_is_rejected`. Request yêu cầu thời lượng giao hàng BE-21.
2. Chỉ ra phản hồi giả lập có mã BE-22 và loại tác vụ `pickup`. Cấu trúc các mảng vẫn phù hợp với schema Duration.
3. Quan sát Terminal. Kết quả đúng là `Ran 1 test` và `OK`. Bên trong bài kiểm thử, Backend phải trả 502 để ngăn giao diện hiển thị sai báo cáo.
4. Chạy lại nhóm tích hợp ở trên để chứng minh 8 đường dẫn hợp lệ vẫn hoạt động với dữ liệu thật.

---

[Mục lục](01%20-%20Mục%20lục.md)  |  Trước · [Kết nối và xử lý lỗi](05%20-%20Kết%20nối%20và%20xử%20lý%20lỗi.md) · [Tiếp đến kiến trúc kết nối](07%20-%20Kiến%20trúc%20kết%20nối%20Backend%20và%20Data%20Engineering.md)
