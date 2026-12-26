# Quản lý người dùng

| Triển khai | Review | Kiểm thử thủ công |
|---|---|---|
| Chưa phân công | Chưa phân công | Chưa phân công |

[CRUD](crud.py) · [Nghiệp vụ](../../application/user_service.py) · [API](../../api/v1/users.py) · [Test](../../../../tests/accounts/users/test_users_crud.py)

- Tạo tài khoản qua service để kiểm tra quyền và băm mật khẩu.
- Cập nhật thông thường chỉ cho phép full_name và email. Đổi vai trò đi qua kiểm tra riêng. Không hỗ trợ xóa vật lý người dùng.
- Chạy từ backend bằng `python -m pytest tests/accounts/users -v` với TEST_DATABASE_URL riêng.

| Ca kiểm thử | Kỳ vọng | Kết quả tự động |
|---|---|---|
| test_user_fields_and_session_isolation | Không nhận session khác, không sửa trường cấm, rollback trả dữ liệu ban đầu | Đạt trên PostgreSQL tạm |
| test_user_update_via_api | Không đổi trạng thái qua API sửa hồ sơ, đọc lại đúng tên mới | Đạt trên PostgreSQL tạm |

Khi bàn giao, ghi người chạy, commit, thời điểm và liên kết kết quả CI trong PR.
