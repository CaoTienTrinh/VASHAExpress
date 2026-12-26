# BE-11 · Phân quyền

[Danh sách nhận việc](../../README.md) · Có mã nguồn

## Phân công

- Người triển khai: Chưa nhận
- Người duyệt: Chưa nhận
- Người kiểm thử: Chưa nhận
- Trạng thái: Chưa bắt đầu
- Ticket / nhánh / PR: —
- Phụ thuộc hoặc vướng mắc: —

## Phạm vi

Tiền tố `/api/v1/`. Phạm vi gồm GET permissions, GET và PUT roles/{role_id}/permissions.

**Đầu việc đề xuất.** Đối chiếu quyền quản trị tối thiểu và quyền của vai trò tự tạo.

[roles.py](../../../app/accounts/api/v1/roles.py) · [role_service.py](../../../app/accounts/application/role_service.py) · [test_api.py](../../../tests/accounts/test_api.py)

## Nghiệm thu

| Ca | Thao tác | Kết quả mong đợi | Thực tế | Người kiểm thử / bằng chứng |
|---|---|---|---|---|
| 01 | Gán ID quyền không tồn tại | 404 | Chưa chạy | — |
| 02 | Gỡ quyền thiết yếu của Admin | 409 | Chưa chạy | — |
| 03 | Vai trò tự tạo cấp quyền Admin trái phép | 403 | Chưa chạy | — |

## Cách kiểm tra

Chạy từ backend với TEST_DATABASE_URL trỏ đến PostgreSQL riêng có tên kết thúc bằng _test. Nếu pytest báo skipped, chưa đủ bằng chứng để nghiệm thu. Lệnh chỉ chạy các test liên quan đã có. Bổ sung ca chưa được bao phủ.

```bash
python -m pytest tests/accounts tests/test_account_services.py -v -k "permission or custom_role"
```

## Bàn giao

- [ ] Đã ghi người nhận, phạm vi và liên kết PR hoặc tài liệu thiết kế.
- [ ] Đã ghi kết quả từng ca, môi trường và commit được kiểm tra.
- [ ] Người duyệt đã kiểm tra ảnh hưởng tới API, quyền truy cập và dữ liệu.
- [ ] Đã ghi cách hoàn tác hoặc lý do không cần hoàn tác.
