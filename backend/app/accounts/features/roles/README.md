# Quản lý vai trò

| Triển khai | Review | Kiểm thử thủ công |
|---|---|---|
| Chưa phân công | Chưa phân công | Chưa phân công |

[CRUD](crud.py) · [Nghiệp vụ](../../application/role_service.py) · [API](../../api/v1/roles.py) · [Test](../../../../tests/accounts/roles/test_roles_crud.py)

- Chỉ sửa name và description. Gán quyền qua API riêng.
- Service kiểm tra quyền quản trị và chặn xóa vai trò còn người dùng. CRUD bảo vệ tên và thao tác xóa vai trò mặc định.
- Chạy từ backend bằng `python -m pytest tests/accounts/roles -v` với TEST_DATABASE_URL riêng.

| Ca kiểm thử | Kỳ vọng | Kết quả tự động |
|---|---|---|
| test_role_policy | Không nhận sai model, không sửa quyền, đổi tên hoặc xóa vai trò mặc định | Đạt trên PostgreSQL tạm |
| test_role_lifecycle | Tạo, sửa, đọc, xóa vai trò thử rồi nhận 404 | Đạt trên PostgreSQL tạm |

Khi bàn giao, ghi người chạy, commit, thời điểm và liên kết kết quả CI trong PR.
