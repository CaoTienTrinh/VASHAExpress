# Đọc kết quả và thiết kế schema

## Từ phản hồi DE đến dữ liệu giao diện

```mermaid
flowchart TD
    A["JSON từ DE"] --> B{"use_case đúng mã?"}
    B -->|Không| X["502 · ANALYTICS_BAD_RESPONSE"]
    B -->|Có| C["TypeAdapter đọc JSON theo schema"]
    C --> D{"Đủ trường và đúng kiểu?"}
    D -->|Không| X
    D -->|Có| E["Ánh xạ tên trường bằng validation_alias"]
    E --> F["Đóng gói thành data"]
    F --> G{"Danh sách có dòng?"}
    G -->|Có| H["Hiển thị bảng hoặc biểu đồ"]
    G -->|Không| I["Hiển thị trạng thái trống"]
```

`use_case` giúp phân biệt hai báo cáo cùng hình dạng. Ví dụ, nếu yêu cầu BE-21 và DE trả BE-22 thì adapter báo lỗi ngay cả khi JSON có đủ trường. Việc kiểm tra kiểu và ánh xạ tên trường diễn ra trong cùng lần Pydantic đọc dữ liệu.

## Thử với BE-19

Ví dụ lấy khu vực có nhiều tác vụ nhất ở Shanghai.

```sh
curl 'http://127.0.0.1:8000/api/v1/analytics/regions?city=Shanghai&top_regions=1'
```

Backend kiểm tra bộ lọc, gọi DE bằng khóa dịch vụ và yêu cầu mã BE-19. Khi dữ liệu hợp lệ, giao diện đọc `data.top_regions[0]`. Nếu mảng rỗng, giao diện cần hiển thị trạng thái chưa có dữ liệu.

| Tên trường DE | Tên trường Backend | Ý nghĩa |
|---|---|---|
| task_count | total_tasks | Số tác vụ trong nhóm |
| avg_duration_min | average_duration_minutes | Thời lượng trung bình tính bằng phút |
| p50_duration_min | p50_duration_minutes | Phân vị 50 do DE cung cấp |
| p90_duration_min | p90_duration_minutes | Phân vị 90 do DE cung cấp |

Các trường khác trong DTO giữ tên DE. Những trường phục vụ chẩn đoán như duration_ms và use_case không được chuyển sang giao diện. BE-19 dùng trung bình các P50 nhóm, không thể diễn giải thành trung vị của tất cả đơn hàng.

Khi bộ lọc không khớp, các danh sách có thể rỗng và các số liệu tổng hợp có thể là null. Giá trị null khác với 0. Một mẫu duy nhất không xác định được trường nào có thể là null. Đối chiếu thêm truy vấn không có kết quả và câu SQL của DE trước khi sửa schema.

## So sánh hai phía

Từ thư mục `backend`, chạy hai lệnh bên dưới. Script đầu gọi DE bằng khóa cục bộ và giữ tối đa một phần tử trong mỗi mảng. Lệnh thứ hai gọi Backend giống cách giao diện sử dụng.

```bash
python3 sample_de.py regions --city Shanghai
curl -sS 'http://127.0.0.1:8000/api/v1/analytics/regions?city=Shanghai&top_regions=1' | python3 -m json.tool
```

Ví dụ rút gọn sau chỉ giữ vài trường của một dòng thành phố để minh họa cách đối chiếu. Số liệu thực tế thay đổi khi nạp lại kho.

**DE** trả dòng ở `by_city[0]`.

```json
{"city":"Shanghai","task_count":200000,"avg_duration_min":139.21}
```

**Backend** trả dòng tương ứng ở `data.by_city[0]`.

```json
{"city":"Shanghai","total_tasks":200000,"average_duration_minutes":139.21}
```

Trong [schemas.py](../app/analytics/schemas.py), lớp `TaskMetrics` khai báo `total_tasks: int = Field(validation_alias="task_count")`. Khi đọc JSON, Pydantic tìm khóa `task_count`. Khi xuất JSON, tên thuộc tính là `total_tasks`. Quy tắc này cũng áp dụng cho dòng theo giờ và ô bản đồ kế thừa `TaskMetrics`.

## Cách xử lý trên giao diện

```javascript
async function loadTopRegion(city) {
  const params = new URLSearchParams({ city, top_regions: "1" });
  const response = await fetch("/api/v1/analytics/regions?" + params);
  if (!response.ok) throw new Error("HTTP " + response.status);
  const { data } = await response.json();
  const first = data.top_regions[0];
  if (!first) return "Chưa có dữ liệu";
  const minutes = first.average_duration_minutes;
  const duration = minutes == null ? "Chưa xác định" : minutes + " phút";
  return first.region_key + " · " + first.total_tasks + " tác vụ · " + duration;
}
```

Ví dụ dùng đường dẫn tương đối. Chạy trên trang cùng origin với Backend hoặc cấu hình proxy của giao diện chuyển `/api` về cổng 8000. Không đưa khóa DE vào mã trình duyệt.

> [!note] Ba trường hợp cần phân biệt
> - `[]` là danh sách không có dòng phù hợp.
> - `null` là giá trị chưa xác định. Ví dụ khi không có tác vụ, BE-23 có thể trả `overall.late_pct` bằng null.
> - `0` là số đo hợp lệ. Kiểm tra bằng `value == null` để tránh thay số 0 bằng thông báo thiếu dữ liệu.

Để tự kiểm tra, chạy `python3 sample_de.py pickup-sla --city UnknownCity`. Quan sát sự khác biệt giữa `overall` và `by_hour`. Đọc [[06 - Kiểm thử và mở rộng]] để đưa trường hợp này vào kiểm thử.

## Demo · Kiểm chứng ánh xạ bằng cùng một bản ghi

Chạy đoạn sau tại `backend/` khi hai dịch vụ đang hoạt động. Hai yêu cầu cùng lọc Shanghai. Đoạn mã chọn đúng dòng thành phố và so sánh giá trị trước, sau khi đổi tên trường.

```bash
python3 - <<'DEMO'
import json
from urllib.request import urlopen
from sample_de import fetch_sample

raw = fetch_sample("regions", "Shanghai")["by_city"][0]
url = "http://127.0.0.1:8000/api/v1/analytics/regions?city=Shanghai"
with urlopen(url, timeout=10) as response:
    mapped = json.load(response)["data"]["by_city"][0]
assert raw["city"] == mapped["city"] == "Shanghai"
for source, target in [("task_count", "total_tasks"),
                       ("avg_duration_min", "average_duration_minutes")]:
    assert raw[source] == mapped[target]
    print(source, "->", target, mapped[target])
DEMO
```

Kết quả mẫu là `200000` tác vụ và `139.21` phút. Nếu giá trị thay đổi ở cả hai phía nhưng phép so sánh vẫn đúng, ánh xạ vẫn giữ nguyên giá trị. Nếu gặp `IndexError`, kiểm tra kho đã có dữ liệu Shanghai chưa.

---

[Mục lục](01%20-%20Mục%20lục.md)  |  Trước · [Danh mục API](03%20-%20Danh%20mục%20và%20hướng%20dẫn%20API.md)  |  Tiếp · [Kết nối và xử lý lỗi](05%20-%20Kết%20nối%20và%20xử%20lý%20lỗi.md)
