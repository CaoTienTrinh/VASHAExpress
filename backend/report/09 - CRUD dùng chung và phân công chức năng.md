# CRUD dùng chung và phân công chức năng

## 1. Đối tượng nào được dùng chung?

```mermaid
classDiagram
    BaseCrud <|-- UserCrud
    BaseCrud <|-- DeletableCrud
    DeletableCrud <|-- RoleCrud
    SqlAccountRepository --> UserCrud
    SqlAccountRepository --> RoleCrud
    class BaseCrud {
        create(session, entity)
        get(session, id)
        update(session, entity, changes)
    }
    class DeletableCrud {
        delete(session, entity)
        before_delete(session, entity)
    }
```

Một tiến trình dùng một instance cho mỗi lớp CRUD cụ thể. Hai worker có hai bộ instance riêng. Lớp cha khóa thao tác khởi tạo và không cho lớp con khai báo trạng thái riêng hay hàm khởi tạo riêng. Mỗi request vẫn có repository và SQLAlchemy Session riêng. Không lưu người dùng, quyền, token hoặc transaction vào singleton.

[BaseCrud](../app/persistence/crud.py) chỉ thêm, đọc theo khóa chính và cập nhật các trường có trong writable. Phương thức update kiểm tra toàn bộ tên trường trước khi thay đổi đối tượng. Muốn xóa vật lý, lớp con phải kế thừa DeletableCrud và triển khai before_delete. Service giữ quyền quyết định commit. Truy vấn phân trang, khóa quản trị và thu hồi token vẫn nằm trong [repository](../app/accounts/repository.py).

## 2. Nhận việc theo chức năng

| Chức năng | Đặc tả, phân công và test | Quy tắc |
|---|---|---|
| Người dùng | [Hồ sơ Users](../app/accounts/features/users/README.md) | Không xóa vật lý. Thay đổi trạng thái và vai trò đi qua service. |
| Vai trò | [Hồ sơ Roles](../app/accounts/features/roles/README.md) | Chặn đổi tên và xóa vai trò mặc định. |

## 3. Tạo bộ khung mới

Từ thư mục backend trên máy phát triển, thay tên ví dụ bằng người được giao việc.

```bash
python3 -m scripts.new_account_feature user_groups --owner "Dev" --reviewer "Reviewer" --tester "QA"
```

Lệnh tạo mã mẫu và README trong `app/accounts/features/user_groups/`, cùng bài kiểm thử trong `tests/accounts/user_groups/`. Tệp CRUD mới chỉ chứa ví dụ để thay bằng model thật. Bài kiểm thử ban đầu cố ý báo lỗi cho đến khi nhóm viết ca kiểm thử thực tế. Lệnh không đăng ký endpoint, tạo bảng hoặc cấp quyền.

1. Người triển khai điền ticket, model, quyền và trường được phép sửa trong README. Kết nối lớp CRUD qua repository, không gọi từ router.
2. Người kiểm thử thay test mẫu, dùng TEST_DATABASE_URL trỏ tới database riêng có tên kết thúc bằng _test. Chạy `python -m pytest -v tests/accounts/user_groups`.
3. Người duyệt kiểm tra cả đường thành công, từ chối quyền, rollback và hai session. Ghi kết quả, người chạy và bằng chứng vào README hoặc PR.

[Mục lục](01%20-%20Mục%20lục.md)
