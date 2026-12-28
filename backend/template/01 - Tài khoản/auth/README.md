# Đăng nhập và phiên

[Danh sách nhận việc](../../README.md) · Có mã nguồn

## Phân công

- Người triển khai: Chưa nhận
- Người duyệt: Chưa nhận
- Người kiểm thử: Chưa nhận
- Trạng thái: Chưa bắt đầu
- Ticket / nhánh / PR: —
- Phụ thuộc hoặc vướng mắc: —

## Phạm vi

Tiền tố `/api/v1/`. Phạm vi gồm POST auth/login, auth/refresh, auth/logout.

**Đầu việc đề xuất.** Kiểm tra vòng đời cookie khi đăng nhập lại và đăng xuất.

[auth.py](../../../app/accounts/api/v1/auth.py) · [auth_service.py](../../../app/accounts/application/auth_service.py) · [test_api.py](../../../tests/accounts/test_api.py)

## Nghiệm thu

| Ca | Thao tác | Kết quả mong đợi | Thực tế | Người kiểm thử / bằng chứng |
|---|---|---|---|---|
| 01 | Đăng nhập đúng | Có cookie HttpOnly, nội dung JSON không lộ token | Chưa chạy | — |
| 02 | Đăng nhập lại rồi dùng refresh token cũ | Bị từ chối với 401 | Chưa chạy | — |
| 03 | Gửi POST từ Origin không hợp lệ | 403 | Chưa chạy | — |

## Cách kiểm tra

Chạy từ backend với TEST_DATABASE_URL trỏ đến PostgreSQL riêng có tên kết thúc bằng _test. Nếu pytest báo skipped, chưa đủ bằng chứng để nghiệm thu. Lệnh chỉ chạy các test liên quan đã có. Bổ sung ca chưa được bao phủ.

```bash
python -m pytest tests/accounts tests/test_account_services.py -v -k "login or origin"
```

## Bàn giao

- [ ] Đã ghi người nhận, phạm vi và liên kết PR hoặc tài liệu thiết kế.
- [ ] Đã ghi kết quả từng ca, môi trường và commit được kiểm tra.
- [ ] Người duyệt đã kiểm tra ảnh hưởng tới API, quyền truy cập và dữ liệu.
- [ ] Đã ghi cách hoàn tác hoặc lý do không cần hoàn tác.
