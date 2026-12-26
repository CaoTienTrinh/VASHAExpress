# Danh mục API

## Chọn báo cáo theo câu hỏi

```mermaid
flowchart TD
    A["Bạn muốn đo gì?"]
    A --> B["Khối lượng tác vụ"]
    A --> C["Thời gian xử lý"]
    A --> D["Vị trí"]
    B --> E["BE-18 · Xu hướng và giờ cao điểm"]
    B --> F["BE-20 · Xếp hạng người giao nhận"]
    B --> G["BE-25 · So sánh giao và lấy"]
    C --> H["BE-21 · Giao hàng"]
    C --> I["BE-22 · Lấy hàng"]
    C --> J["BE-23 · Đúng hẹn"]
    D --> K["BE-19 · Theo khu vực"]
    D --> L["BE-24 · Theo ô bản đồ"]
```

Chọn BE-19 khi muốn xếp hạng khu vực theo mã định danh. Chọn BE-24 khi cần tọa độ để vẽ bản đồ. Một ô lưới có thể cắt qua nhiều khu vực nên hai bảng xếp hạng có thể khác nhau.

## Tra cứu hợp đồng

Tất cả đều dùng GET. Ghép đường dẫn trong bảng với `/api/v1/analytics/` ở Backend hoặc `/api/v1/logistics/` ở DE. Cả 8 API nhận `city` tùy chọn, phân biệt chữ hoa và chữ thường. Bỏ tham số này để truy vấn tất cả thành phố.

| Mã | Đường dẫn | Bộ lọc ngoài city | Trường trong data |
|---|---|---|---|
| BE-18 | time-trend | task_type, date_from, date_to | peak_hour, daily, hourly, weekday |
| BE-19 | regions | task_type, top_regions | by_city, top_regions, by_aoi_type |
| BE-20 | couriers | task_type, limit, sort_by | summary, couriers |
| BE-21 | delivery-duration | aoi_type | task_type, by_city, distribution_buckets, by_hour |
| BE-22 | pickup-duration | aoi_type | task_type, by_city, distribution_buckets, by_hour |
| BE-23 | pickup-sla | date_from, date_to, aoi_type | overall, by_city, by_hour |
| BE-24 | spatial-density | task_type, min_tasks, limit | grid_resolution_deg, cell_count, hotspots, cells |
| BE-25 | compare-modes | Không có | overall, by_city, by_hour |

- `task_type` nhận `all` (mặc định), `delivery` hoặc `pickup`.
- Ngày dùng định dạng YYYY-MM-DD. Hai mốc được tính vào khoảng lọc. Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.
- BE-19 giới hạn 1–200 khu vực, mặc định 25. Giới hạn chỉ tác động đến danh sách top_regions.
- BE-20 giới hạn 1–200 người giao nhận, mặc định 30. Chọn sort_by trong total_tasks (mặc định), tasks_per_active_day hoặc avg_duration_min.
- BE-24 trả tối đa 5.000 ô, mặc định 500. min_tasks là số tác vụ tối thiểu trong mỗi ô, mặc định 1.
- **Lưu ý BE-21 và BE-22**. DE chỉ áp dụng aoi_type cho distribution_buckets. Hai nhóm by_city và by_hour vẫn tổng hợp trên toàn thành phố.

## Thực hành bằng Swagger

1. Mở [Swagger Backend](http://127.0.0.1:8000/docs), mở nhóm **Analytics** và chọn **GET /api/v1/analytics/regions**.
2. Nhấn **Try it out**. Nhập `Shanghai` vào `city`, chọn `all` và nhập `1` vào `top_regions`.
3. Nhấn **Execute**. Trong **Server response**, kiểm tra mã HTTP và mở **Response body**. Đọc `data.by_city` để biết quy mô và `data.top_regions` để tìm nhóm đứng đầu.
4. Đổi `task_type` thành `pickup` rồi chạy lại. Kết quả giờ chỉ gồm tác vụ lấy hàng. Khi dùng `all`, các dòng giao và lấy của cùng một khu vực có thể tách riêng vì DE nhóm theo `task_type`.
5. Thử nhập `201` cho `top_regions`. Swagger hoặc Backend sẽ báo vượt giới hạn. Đặt lại giá trị trong khoảng 1–200.

## Thực hành bằng Terminal

Chạy dòng khai báo `base` một lần, sau đó chọn lệnh theo nhu cầu. Dấu nháy quanh URL giúp shell giữ nguyên dấu `&`.

```bash
base='http://127.0.0.1:8000/api/v1/analytics'
curl -sS "$base/time-trend?city=Shanghai&date_from=2021-05-01&date_to=2021-05-07"
curl -sS "$base/regions?city=Shanghai&top_regions=1"
curl -sS "$base/couriers?city=Shanghai&limit=5&sort_by=total_tasks"
curl -sS "$base/delivery-duration?city=Shanghai&aoi_type=1"
curl -sS "$base/pickup-duration?city=Shanghai&aoi_type=1"
curl -sS "$base/pickup-sla?city=Shanghai&date_from=2021-05-01"
curl -sS "$base/spatial-density?city=Shanghai&min_tasks=10&limit=5"
curl -sS "$base/compare-modes?city=Shanghai"
```

## Đọc đúng kết quả

| Báo cáo | Trường nên xem trước | Cách diễn giải |
|---|---|---|
| BE-18 | `peak_hour` | Giờ có nhiều tác vụ nhất. Giá trị 0 là nửa đêm, null là chưa có kết quả. |
| BE-19 | `top_regions` | Danh sách giảm dần theo số tác vụ. Dùng `region_key` để phân biệt loại tác vụ và thành phố. |
| BE-20 | `summary`, `couriers` | Tổng hợp và danh sách xếp hạng có phạm vi khác nhau. `limit` chỉ cắt danh sách. |
| BE-21, BE-22 | `valid_duration_tasks`, `p50_min`, `p90_min` | So sánh số tác vụ có thời lượng hợp lệ trước khi đối chiếu các phân vị. |
| BE-23 | `in_window_pct`, `before_deadline_sla_pct` | Đúng trong khung giờ và không quá hạn là hai tiêu chí khác nhau. Tác vụ đến sớm cũng có thể đạt tiêu chí thứ hai. |
| BE-24 | `cells`, `hotspots` | Dùng lat và lng để vẽ từng ô. Hotspots là tối đa 10 ô đầu của danh sách đã lọc. |
| BE-25 | `overall`, `by_hour` | Nhận diện loại tác vụ qua `task_type` trong overall. Đọc riêng delivery_tasks và pickup_tasks theo giờ. |

> [!warning] Bộ lọc chung của dashboard
> Chỉ gửi `date_from` và `date_to` cho BE-18 và BE-23. Các route từ chối tham số thừa bằng HTTP 422. Xem [[04 - Kết nối và xử lý lỗi]] khi gặp lỗi.

## Demo từng API trên dữ liệu Shanghai

Mở liên kết của từng bài trên máy chạy Backend hoặc dán tham số vào Swagger. Mọi đường dẫn trường bên dưới đều tính từ `data`. Số liệu là kết quả đối chiếu trên kho mẫu khi viết tài liệu. Sau khi nạp lại kho, ưu tiên kiểm tra quan hệ giữa các trường thay vì yêu cầu số liệu cố định.

### BE-18 · Tìm giờ cao điểm

**Câu hỏi.** Trong tuần đầu tháng 5, giờ nào có nhiều tác vụ nhất?

1. [Chạy truy vấn BE-18](http://127.0.0.1:8000/api/v1/analytics/time-trend?city=Shanghai&date_from=2021-05-01&date_to=2021-05-07).
2. Đọc `peak_hour` rồi tìm dòng có `hour_of_day` tương ứng trong `hourly`. So sánh `total_tasks` của dòng đó với các giờ còn lại.
3. **Kết quả mẫu.** Giờ cao điểm là **11 giờ**. Đây là tổng theo giờ trong cả khoảng ngày.
4. **Thử thay đổi.** Đổi `date_to` thành `2021-05-01`. Kiểm tra `daily` chỉ còn ngày 1 tháng 5.

### BE-19 · Xếp hạng khu vực

**Câu hỏi.** Vùng đứng đầu đóng góp bao nhiêu tác vụ?

1. [Chạy truy vấn BE-19](http://127.0.0.1:8000/api/v1/analytics/regions?city=Shanghai&top_regions=1).
2. Đối chiếu `top_regions[0].region_key` và `total_tasks` của dòng đó với `by_city[0].total_tasks`.
3. **Kết quả mẫu.** Nhóm **pickup:Shanghai:5** có **88.747** tác vụ trên tổng 200.000.
4. **Thử thay đổi.** Đổi `top_regions` từ 1 lên 3. Bảng xếp hạng dài hơn nhưng tổng thành phố giữ nguyên.

### BE-20 · So sánh người giao nhận

**Câu hỏi.** Ai xử lý nhiều tác vụ nhất theo cách DE nhóm dữ liệu?

1. [Chạy truy vấn BE-20](http://127.0.0.1:8000/api/v1/analytics/couriers?city=Shanghai&limit=5&sort_by=total_tasks).
2. Xem `couriers[0].courier_key`, `total_tasks` và `active_days`. So sánh với `summary.total_couriers`.
3. **Kết quả mẫu.** Dòng **pickup:Shanghai:14059** có **7.055** tác vụ trong 151 ngày hoạt động. Danh sách chỉ hiện 5 dòng.
4. **Thử thay đổi.** Đổi `sort_by` thành `tasks_per_active_day`. Giải thích vì sao xếp hạng theo năng suất mỗi ngày có thể khác xếp hạng theo tổng.

### BE-21 · Thời lượng giao hàng

**Câu hỏi.** Thời lượng giao hàng điển hình khác nhóm giao lâu như thế nào?

1. [Chạy truy vấn BE-21](http://127.0.0.1:8000/api/v1/analytics/delivery-duration?city=Shanghai&aoi_type=1).
2. Đọc `by_city[0].p50_min` và `p90_min`. Xem thêm `valid_duration_tasks` để biết số tác vụ có thời lượng hợp lệ.
3. **Kết quả mẫu.** P50 là **78 phút**, P90 là **204 phút**. Hai số này áp dụng cho toàn thành phố.
4. **Thử thay đổi.** Bỏ `aoi_type` và so sánh `distribution_buckets`. Bộ lọc này chỉ áp dụng cho phân bố.

### BE-22 · Thời lượng lấy hàng

**Câu hỏi.** Tác vụ lấy hàng có trung vị cao hơn giao hàng không?

1. [Chạy truy vấn BE-22](http://127.0.0.1:8000/api/v1/analytics/pickup-duration?city=Shanghai&aoi_type=1).
2. Kiểm tra `task_type` là `pickup`. So sánh `by_city[0].p50_min` với BE-21 trên cùng thành phố.
3. **Kết quả mẫu.** Trung vị lấy hàng là **122 phút**, cao hơn giao hàng **44 phút** trong mẫu này.
4. **Thử thay đổi.** Đổi cả hai báo cáo sang `city=Yantai` rồi so sánh lại. Tránh dùng kết quả Shanghai để kết luận cho mọi thành phố.

### BE-23 · Giải thích tỷ lệ đúng hẹn

**Câu hỏi.** Tại sao hai chỉ số SLA khác nhau?

1. [Chạy truy vấn BE-23](http://127.0.0.1:8000/api/v1/analytics/pickup-sla?city=Shanghai&date_from=2021-05-01).
2. Trong `overall`, so sánh `in_window_pct` và `before_deadline_sla_pct`. Cộng `early_count` với `in_window_count` rồi chia cho `total_pickups`.
3. **Kết quả mẫu.** Có 28.152 lượt sớm và 70.778 lượt trong khung giờ trên 100.000 lượt. Tỷ lệ không quá hạn là **98,93%**, còn đúng khung giờ là **70,78%**.
4. **Thử thay đổi.** Thêm `date_to=2021-05-07`. Kiểm tra lại phép tính với tổng mới, chỉ chia khi tổng lớn hơn 0.

### BE-24 · Đọc điểm nóng trên bản đồ

**Câu hỏi.** Ô lưới nào có mật độ tác vụ cao nhất?

1. [Chạy truy vấn BE-24](http://127.0.0.1:8000/api/v1/analytics/spatial-density?city=Shanghai&min_tasks=10&limit=5).
2. Đọc `hotspots[0].lat`, `lng` và `total_tasks`. Tìm lại tọa độ này trong `cells`.
3. **Kết quả mẫu.** Ô gần **31,33° Bắc, 121,54° Đông** có **4.113** tác vụ. `cell_count=5` phản ánh giới hạn truy vấn.
4. **Thử thay đổi.** Giảm `limit` xuống 2. Đếm lại số ô trả về và số điểm nóng.

### BE-25 · So sánh giao và lấy hàng

**Câu hỏi.** Tỷ trọng hai loại tác vụ có cân bằng theo từng giờ không?

1. [Chạy truy vấn BE-25](http://127.0.0.1:8000/api/v1/analytics/compare-modes?city=Shanghai).
2. Tìm hai dòng `overall` theo `task_type` rồi xem `share_pct`. Sau đó so sánh `delivery_tasks` và `pickup_tasks` tại giờ 0 trong `by_hour`.
3. **Kết quả mẫu.** Tổng mẫu chia đều **50% mỗi loại** nhưng lúc 0 giờ có 0 lượt giao và 5 lượt lấy.
4. **Thử thay đổi.** Đổi thành phố hoặc bỏ `city`. Nêu rõ mẫu được nạp có giới hạn số dòng mỗi file nên tỷ trọng này chưa đại diện cho toàn bộ dữ liệu.

---

[Mục lục](00%20-%20Mục%20lục.md)  |  Trước · [Kiến trúc và trách nhiệm](01%20-%20Kiến%20trúc%20và%20trách%20nhiệm.md)  |  Tiếp · [Đọc kết quả và thiết kế schema](03%20-%20Ánh%20xạ%20dữ%20liệu%20và%20thiết%20kế%20schema.md)
