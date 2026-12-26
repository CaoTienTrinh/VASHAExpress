# VASHAExpress · Sổ tay Backend

[Bảng nhận việc và kiểm thử theo chức năng](../template/README.md)

Bắt đầu bằng một câu hỏi thực tế. **Ở Shanghai, khu vực nào có nhiều tác vụ nhất?** Ta sẽ dùng báo cáo BE-19 để đi từ thao tác trên Swagger đến cách Backend kiểm tra và đổi tên từng trường dữ liệu.

## Mở tài liệu trong Obsidian

1. Trong Obsidian, chọn **Open folder as vault** và mở thư mục `backend`. Nếu đã mở cả repo dưới dạng vault, chỉ cần mở `backend/report/01 - Mục lục.md`.
2. Chọn **Reading view** để đọc sơ đồ. Trong **Live Preview**, đưa con trỏ ra ngoài khối Mermaid. Ở **Source mode**, bạn sẽ thấy mã sơ đồ để chỉnh sửa.
3. Nhấn các liên kết bên dưới để đổi ghi chú. Các nút trong sơ đồ chỉ minh họa luồng đọc. Mỗi ghi chú đều có đường về mục lục ở cuối trang.

```mermaid
flowchart TD
    A["Bạn cần làm gì?"]
    A --> B["Chạy dịch vụ"]
    A --> C["Tích hợp giao diện"]
    A --> D["Sửa Backend"]
    B --> E["05 · Kết nối và chẩn đoán"]
    C --> F["03 · Chọn API"]
    F --> G["04 · Đọc dữ liệu"]
    D --> H["02 · Kiến trúc"]
    A --> J["07 · Kết nối Backend với DE"]
    H --> K["08 · Tài khoản và phân quyền"]
    H --> I["06 · Kiểm thử"]
```

| Ghi chú | Câu hỏi cần trả lời |
|---|---|
| [[02 - Kiến trúc và trách nhiệm\|02 · Kiến trúc]] | Accounts ghi PostgreSQL và Analytics đọc DE như thế nào? |
| [[03 - Danh mục và hướng dẫn API\|03 · API]] | Biểu đồ cần gọi endpoint nào? Bộ lọc nào hợp lệ? |
| [[04 - Ánh xạ dữ liệu và thiết kế schema\|04 · Schema]] | Vì sao DE trả `task_count` còn giao diện nhận `total_tasks`? |
| [[05 - Kết nối và xử lý lỗi\|05 · Kết nối]] | Chạy Docker thế nào? Khi nào cần kiểm tra khóa? |
| [[06 - Kiểm thử và mở rộng\|06 · Kiểm thử]] | Làm sao xác nhận thay đổi không làm hỏng các báo cáo khác? |
| [[07 - Kiến trúc kết nối Backend và Data Engineering]] | Hai container kết nối và xác thực thế nào? |
| [[08 - Tài khoản và phân quyền]] | Khởi tạo Admin và kiểm tra quyền truy cập thế nào? |
| [[09 - CRUD dùng chung và phân công chức năng]] | Kế thừa CRUD, phân công và kiểm thử như thế nào? |
| [[10 - Phản hồi API và phân trang dùng chung]] | Controller trả dữ liệu, phân trang và xử lý lỗi thế nào? |

## Thử truy vấn đầu tiên

Nếu máy chưa có dữ liệu hoặc chưa khởi động Docker, đọc [[05 - Kết nối và xử lý lỗi]] trước. Các lệnh trong sổ tay chạy từ thư mục `backend/` trừ khi có chỉ dẫn khác.

```bash
curl -sS 'http://127.0.0.1:8000/api/v1/analytics/regions?city=Shanghai&top_regions=1' | python3 -m json.tool
```

Tìm `data.top_regions`. Nếu có kết quả, phần tử đầu tiên cho biết `region_key` và `total_tasks`. Mở [[04 - Ánh xạ dữ liệu và thiết kế schema]] để hiểu vì sao con số đó có thể nhỏ hơn tổng của thành phố.

> [!tip] Đọc trên Git
> Các trang cũng có [liên kết Markdown](02%20-%20Kiến%20trúc%20và%20trách%20nhiệm.md) để dùng ngoài Obsidian. Xem thêm [API](03%20-%20Danh%20mục%20và%20hướng%20dẫn%20API.md), [schema](04%20-%20Ánh%20xạ%20dữ%20liệu%20và%20thiết%20kế%20schema.md), [kết nối](05%20-%20Kết%20nối%20và%20xử%20lý%20lỗi.md) và [kiểm thử](06%20-%20Kiểm%20thử%20và%20mở%20rộng.md).

## Kịch bản demo cho buổi họp nhóm

Mở [Swagger](http://127.0.0.1:8000/docs) và Terminal tại thư mục `backend/`. Dành khoảng 10 phút cho một lượt trình bày.

1. **Kết nối · 1 phút.** Dùng [[05 - Kết nối và xử lý lỗi]] để phân biệt truy cập trực tiếp DE với truy cập qua Backend.
2. **Kiến trúc · 2 phút.** Mở [[02 - Kiến trúc và trách nhiệm]], chạy một yêu cầu đúng và một yêu cầu sai, sau đó chỉ ra điểm dừng trên sơ đồ.
3. **Dữ liệu · 4 phút.** Chọn một trong tám bài ở [[03 - Danh mục và hướng dẫn API]]. Nếu chỉ đủ thời gian cho một ví dụ, chọn BE-23 để giải thích sự khác nhau giữa đúng khung giờ và không quá hạn.
4. **Ánh xạ · 2 phút.** Dùng [[04 - Ánh xạ dữ liệu và thiết kế schema]] để đối chiếu cùng một bản ghi trước và sau khi qua Backend.
5. **Kiểm thử · 1 phút.** Chạy bài kiểm tra sai mã báo cáo trong [[06 - Kiểm thử và mở rộng]]. Kết thúc bằng việc giải thích tại sao hai phản hồi cùng cấu trúc vẫn có thể khác nghiệp vụ.

[Kiến trúc kết nối Backend và Data Engineering](07%20-%20Kiến%20trúc%20kết%20nối%20Backend%20và%20Data%20Engineering.md)

## Tổ chức mã nguồn

[[11 - Tổ chức chức năng và phiên bản API]] giải thích cách router của từng module tạo ra đường dẫn /api/v1.
