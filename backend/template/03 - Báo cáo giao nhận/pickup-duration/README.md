# BE-22 · Thời lượng lấy hàng

[Danh sách nhận việc](../../README.md) · Có mã nguồn

## Phân công

- Người triển khai: Chưa nhận
- Người duyệt: Chưa nhận
- Người kiểm thử: Chưa nhận
- Trạng thái: Chưa bắt đầu
- Ticket / nhánh / PR: —
- Phụ thuộc hoặc vướng mắc: —

## Phạm vi

GET `/api/v1/analytics/pickup-duration`. Giao diện đọc `data.by_city`. Dùng chung router và adapter với bảy báo cáo khác.

**Đầu việc đề xuất.** Kiểm tra mã BE-22 để tránh nhầm với giao hàng.

[router.py](../../../app/analytics/router.py) · [schemas.py](../../../app/analytics/schemas.py) · [test_analytics.py](../../../tests/test_analytics.py)

## Nghiệm thu

| Ca | Thao tác | Kết quả mong đợi | Thực tế | Người kiểm thử / bằng chứng |
|---|---|---|---|---|
| 01 | Truy vấn Shanghai | task_type là pickup, kiểm tra p50_min và p90_min khi có dữ liệu | Chưa chạy | — |
| 02 | aoi_type=abc | 422 | Chưa chạy | — |
| 03 | Truy vấn UnknownCity | 200, data.by_city là mảng rỗng | Chưa chạy | — |

## Cách kiểm tra

Chạy khi Backend và DE đã có dữ liệu Shanghai. Lệnh đầu xem JSON, hai lệnh sau kiểm tra lỗi và dữ liệu trống.

```bash
curl -fsS 'http://127.0.0.1:8000/api/v1/analytics/pickup-duration?city=Shanghai&aoi_type=1' | python3 -m json.tool
curl -i 'http://127.0.0.1:8000/api/v1/analytics/pickup-duration?aoi_type=abc'
curl -fsS 'http://127.0.0.1:8000/api/v1/analytics/pickup-duration?city=UnknownCity' | python3 -m json.tool
```

Nếu cần bổ sung test riêng, dùng `tests/analytics/test_pickup_duration.py` để giảm xung đột khi nhiều người sửa cùng lúc.

## Bàn giao

- [ ] Đã ghi người nhận, phạm vi và liên kết PR hoặc tài liệu thiết kế.
- [ ] Đã ghi kết quả từng ca, môi trường và commit được kiểm tra.
- [ ] Người duyệt đã kiểm tra ảnh hưởng tới API, quyền truy cập và dữ liệu.
- [ ] Đã ghi cách hoàn tác hoặc lý do không cần hoàn tác.
