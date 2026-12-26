# {name}

| Công việc | Người phụ trách |
|---|---|
| Triển khai | {owner} |
| Duyệt code | {reviewer} |
| Kiểm thử | {tester} |

## Phạm vi

- Ticket và PR cần điền
- Model, bảng và API cần điền
- Ghi rõ thao tác được phép, trường được sửa, quyền tương ứng và cách rollback.

| Tình huống | Kỳ vọng | Kết quả thực tế | Người chạy và bằng chứng |
|---|---|---|---|
| Tạo và đọc | Đúng dữ liệu, đúng quyền | Chưa chạy | |
| Sửa trường hợp lệ | Chỉ thay đổi trường cho phép | Chưa chạy | |
| Gửi trường bị cấm | Không ghi dữ liệu | Chưa chạy | |
| Xóa hoặc vô hiệu hóa | Theo quy tắc nghiệp vụ | Chưa chạy | |
| Danh sách có phân trang | Kiểm tra tổng theo bộ lọc, trang cuối và trang rỗng | Chưa chạy | |
| Tham số bất hợp lệ | page=0 hoặc page_size=101 trả 422 | Chưa chạy | |
| Hai session đồng thời | Không lẫn transaction | Chưa chạy | |

[CRUD](crud.py) · [Kiểm thử](../../../../tests/accounts/{name}/test_{name}_crud.py)

Chạy từ backend trên PostgreSQL test riêng bằng lệnh sau.

```bash
python -m pytest -v tests/accounts/{name}
```
