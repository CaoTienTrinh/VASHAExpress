# Đơn giao hàng

[Danh sách nhận việc](../../README.md) · Cần chốt yêu cầu

## Phân công

- Người triển khai: Chưa nhận
- Người duyệt: Chưa nhận
- Người kiểm thử: Chưa nhận
- Trạng thái: Chưa bắt đầu
- Ticket / nhánh / PR: —
- Phụ thuộc hoặc vướng mắc: —

## Phạm vi

Hiện có bảng `delivery_orders`. Chưa có hợp đồng API được xác nhận. Đây là việc thiết kế trước khi lập trình.

**Đầu việc đề xuất.** Chốt nguồn dữ liệu, quyền đọc và quy ước thời gian cho accept_time, delivery_time, delivery_gps_time.

[002_create_operational_schema.sql](../../../database/scripts/002_create_operational_schema.sql) · [10 - Phản hồi API và phân trang dùng chung.md](../../../report/10%20-%20Ph%E1%BA%A3n%20h%E1%BB%93i%20API%20v%C3%A0%20ph%C3%A2n%20trang%20d%C3%B9ng%20chung.md)

## Nghiệm thu

| Ca | Thao tác | Kết quả mong đợi | Thực tế | Người kiểm thử / bằng chứng |
|---|---|---|---|---|
| 01 | Đối chiếu order_id giữa các thành phố | Ghi rõ phạm vi duy nhất và chính sách khi trùng khóa | Chưa chạy | — |
| 02 | Xem trường thời gian thiếu hoặc sai định dạng | Có ví dụ JSON và quy tắc xử lý null | Chưa chạy | — |
| 03 | Review với giao diện và DE | Chốt bộ lọc, phân trang, lỗi và quyền trên từng thao tác | Chưa chạy | — |

## Cách kiểm tra

Đọc SQL bằng lệnh dưới, không thay đổi database. Ghi quyết định và ví dụ JSON vào phiếu này trước khi mở PR triển khai.

```bash
grep -A 22 'EXISTS delivery_orders' database/scripts/002_create_operational_schema.sql
```

## Bàn giao

- [ ] Đã ghi người nhận, phạm vi và liên kết PR hoặc tài liệu thiết kế.
- [ ] Đã ghi kết quả từng ca, môi trường và commit được kiểm tra.
- [ ] Người duyệt đã kiểm tra ảnh hưởng tới API, quyền truy cập và dữ liệu.
- [ ] Đã ghi cách hoàn tác hoặc lý do không cần hoàn tác.
