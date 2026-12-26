# BE-18 · Xu hướng thời gian

[Danh sách nhận việc](../../README.md) · Có mã nguồn

## Phân công

- Người triển khai: Chưa nhận
- Người duyệt: Chưa nhận
- Người kiểm thử: Chưa nhận
- Trạng thái: Chưa bắt đầu
- Ticket / nhánh / PR: —
- Phụ thuộc hoặc vướng mắc: —

## Phạm vi

GET `/api/v1/analytics/time-trend`. Giao diện đọc `data.daily`. Dùng chung router và adapter với bảy báo cáo khác.

**Đầu việc đề xuất.** Đối chiếu peak_hour với hourly.

[router.py](../../../app/analytics/router.py) · [schemas.py](../../../app/analytics/schemas.py) · [test_analytics.py](../../../tests/test_analytics.py)

## Nghiệm thu

| Ca | Thao tác | Kết quả mong đợi | Thực tế | Người kiểm thử / bằng chứng |
|---|---|---|---|---|
| 01 | Truy vấn Shanghai | Giờ cao điểm ứng với số tác vụ lớn nhất | Chưa chạy | — |
| 02 | date_from=2021-05-07&date_to=2021-05-01 | 422 | Chưa chạy | — |
| 03 | Truy vấn UnknownCity | 200, data.daily là mảng rỗng | Chưa chạy | — |

## Cách kiểm tra

Chạy khi Backend và DE đã có dữ liệu Shanghai. Lệnh đầu xem JSON, hai lệnh sau kiểm tra lỗi và dữ liệu trống.

```bash
curl -fsS 'http://127.0.0.1:8000/api/v1/analytics/time-trend?city=Shanghai&date_from=2021-05-01&date_to=2021-05-07' | python3 -m json.tool
curl -i 'http://127.0.0.1:8000/api/v1/analytics/time-trend?date_from=2021-05-07&date_to=2021-05-01'
curl -fsS 'http://127.0.0.1:8000/api/v1/analytics/time-trend?city=UnknownCity' | python3 -m json.tool
```

Nếu cần bổ sung test riêng, dùng `tests/analytics/test_time_trend.py` để giảm xung đột khi nhiều người sửa cùng lúc.

## Bàn giao

- [ ] Đã ghi người nhận, phạm vi và liên kết PR hoặc tài liệu thiết kế.
- [ ] Đã ghi kết quả từng ca, môi trường và commit được kiểm tra.
- [ ] Người duyệt đã kiểm tra ảnh hưởng tới API, quyền truy cập và dữ liệu.
- [ ] Đã ghi cách hoàn tác hoặc lý do không cần hoàn tác.
