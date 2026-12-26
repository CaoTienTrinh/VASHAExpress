# Quản lý tài khoản

[Danh sách nhận việc](../../README.md) · Có mã nguồn

## Phân công

- Người triển khai: Chưa nhận
- Người duyệt: Chưa nhận
- Người kiểm thử: Chưa nhận
- Trạng thái: Chưa bắt đầu
- Ticket / nhánh / PR: —
- Phụ thuộc hoặc vướng mắc: —

## Phạm vi

Tiền tố `/api/v1/`. Phạm vi gồm GET, POST users và GET, PATCH users/{user_id}.

**Đầu việc đề xuất.** Kiểm tra phân trang, bộ lọc và giới hạn trường được sửa.

[users.py](../../../app/accounts/api/v1/users.py) · [user_service.py](../../../app/accounts/application/user_service.py) · [test_api.py](../../../tests/accounts/test_api.py)

## Nghiệm thu

| Ca | Thao tác | Kết quả mong đợi | Thực tế | Người kiểm thử / bằng chứng |
|---|---|---|---|---|
| 01 | Lọc theo tên và lấy hai trang liên tiếp | Tổng theo bộ lọc đúng, ID không trùng khi dữ liệu ổn định | Chưa chạy | — |
| 02 | Tạo username trùng | 409 | Chưa chạy | — |
| 03 | Gửi is_active qua API sửa hồ sơ | 422 | Chưa chạy | — |

## Cách kiểm tra

Chạy từ backend với TEST_DATABASE_URL trỏ đến PostgreSQL riêng có tên kết thúc bằng _test. Nếu pytest báo skipped, chưa đủ bằng chứng để nghiệm thu. Lệnh chỉ chạy các test liên quan đã có. Bổ sung ca chưa được bao phủ.

```bash
python -m pytest tests/accounts tests/test_account_services.py -v -k "user or duplicate"
```

## Bàn giao

- [ ] Đã ghi người nhận, phạm vi và liên kết PR hoặc tài liệu thiết kế.
- [ ] Đã ghi kết quả từng ca, môi trường và commit được kiểm tra.
- [ ] Người duyệt đã kiểm tra ảnh hưởng tới API, quyền truy cập và dữ liệu.
- [ ] Đã ghi cách hoàn tác hoặc lý do không cần hoàn tác.
