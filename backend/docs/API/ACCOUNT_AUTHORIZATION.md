# Nhóm A – API quản lý tài khoản và phân quyền

Phạm vi: BE-01 đến BE-11 và Endpoint kỹ thuật làm mới Access Token. Tuân thủ [API_SPECIFICATION.md](../API_SPECIFICATION.md), `SYSTEM_SCOPE.md` và `DATABASE_SCHEMA.md`.

## 1. Quy tắc chung của nhóm

- Không hỗ trợ đăng ký công khai; Admin tạo tài khoản và cung cấp mật khẩu ban đầu.
- Hash mật khẩu bằng Argon2; không lưu mật khẩu gốc, không trả password hash hoặc Refresh Token hash trong Response.
- BE-03, BE-04 chỉ thao tác trên tài khoản hiện tại. BE-05 đến BE-11 dành cho Admin có Permission tương ứng.
- Tài khoản bị vô hiệu hóa không được đăng nhập, làm mới token hoặc truy cập API yêu cầu xác thực.
- Mọi thao tác Database phải đảm bảo tính toàn vẹn dữ liệu.

### 1.1. Bảo vệ quyền quản trị

- Hỗ trợ nhiều tài khoản ADMIN, không giới hạn số lượng ở mức nghiệp vụ; các Admin có quyền quản trị ngang nhau và được quản lý các Admin khác.
- Admin không được tự vô hiệu hóa hoặc tự hạ Role của mình.
- Luôn duy trì tối thiểu một Admin đang hoạt động và có đủ Permission quản trị thiết yếu; không vô hiệu hóa hoặc hạ Role của Admin đang hoạt động cuối cùng.
- Không xóa hoặc đổi tên Role mặc định ADMIN và USER; được sửa mô tả. Chỉ xóa Role tự tạo khi không còn tài khoản sử dụng.
- Không loại bỏ Permission quản trị thiết yếu khỏi Role ADMIN. Thay đổi Permission của Role ảnh hưởng đến mọi tài khoản mang Role đó.
- Các thao tác quản trị đồng thời không được vi phạm những quy tắc bảo vệ trên.

### 1.2. Chính sách mật khẩu và truy cập lần đầu

- Mật khẩu dài 8–128 ký tự. Bắt buộc đổi mật khẩu khởi tạo trước khi sử dụng chức năng nghiệp vụ, áp dụng cả ADMIN và USER.
- Backend kiểm tra `must_change_password`; không cho truy cập API nghiệp vụ khi còn yêu cầu đổi mật khẩu. Frontend điều hướng đến giao diện đổi mật khẩu. Khi `must_change_password = true`, chỉ cho phép Login (BE-01), Logout (BE-02), xem thông tin cá nhân (BE-03), đổi mật khẩu (BE-04) và Refresh (mục 4.12), theo điều kiện xác thực tương ứng. Các API nghiệp vụ còn lại trả `403 Forbidden` nếu đã xác thực.
- Mật khẩu mới phải khác mật khẩu hiện tại trong mọi lần đổi mật khẩu.

### 1.3. Permission nhóm A

| Permission | Chức năng |
|---|---|
| `user.create` | BE-05 |
| `user.view` | BE-06, BE-07 |
| `user.update` | BE-08 |
| `user.status.manage` | BE-09 |
| `role.manage` | BE-10 |
| `permission.manage` | BE-11 |

- ADMIN mặc định có cả sáu quyền; USER mặc định không có các quyền này. BE-01–04 và refresh không yêu cầu Permission riêng; vẫn áp dụng điều kiện xác thực, quyền sở hữu và giới hạn nghiệp vụ.

- Cả sáu Permission nhóm A là tập quyền quản trị thiết yếu, không được loại bỏ khỏi ADMIN. Permission nhóm khác xác định sau.

### 1.4. Khởi tạo dữ liệu

- Sử dụng Seed Script để khởi tạo ADMIN, USER, danh sách Permission đã chốt, ánh xạ Role–Permission mặc định và Admin đầu tiên.
- Admin khởi tạo có `is_active = true`, `must_change_password = true`, `created_by = NULL`; mật khẩu tuân thủ chính sách chung.
- Không hardcode mật khẩu trong source code; chạy lại không tạo dữ liệu trùng hoặc ghi đè mật khẩu tài khoản đã tồn tại. Không cần Endpoint mới.

## 2. Xác thực và quản lý Token

### 2.1. Access Token

- JWT, thuật toán HS256, thời hạn 30 phút (1800 giây); không lưu trong Database.
- Claim tối thiểu: `sub` (User ID), `iat` (thời điểm cấp), `exp` (thời điểm hết hạn).
- Kiểm tra chữ ký và thời hạn theo cơ chế stateless; xác định tài khoản qua `sub`, kiểm tra trạng thái và quyền hiện tại từ Database theo yêu cầu API.
- Access Token đã cấp không bị thu hồi trực tiếp; có thể tiếp tục được chấp nhận đến khi hết hạn nếu trạng thái tài khoản và quyền vẫn hợp lệ.

### 2.2. Refresh Token

- Thời hạn 7 ngày (604800 giây); sinh ngẫu nhiên bằng bộ sinh số ngẫu nhiên an toàn mật mã, không chứa thông tin nhạy cảm và không thể dễ dàng dự đoán.
- Chỉ lưu SHA-256 hash trong bảng `refresh_tokens`; mỗi tài khoản có tối đa một token chưa bị thu hồi.
- Đăng nhập mới phải thu hồi token chưa bị thu hồi trước đó (kể cả đã hết hạn) và lưu token mới trong cùng transaction.
- Không chấp nhận token hết hạn, bị thu hồi hoặc thuộc tài khoản bị vô hiệu hóa.
- Đăng xuất, đổi mật khẩu thành công hoặc vô hiệu hóa tài khoản phải thu hồi Refresh Token tương ứng; kích hoạt lại không khôi phục token đã thu hồi.
- Không áp dụng Rotation; thời hạn cố định 7 ngày kể từ khi cấp, không gia hạn khi refresh. Access Token hết hạn không đồng nghĩa với đăng xuất.

### 2.3. Cookie

Cả hai token được lưu trong HttpOnly Cookie, Backend đọc token từ Cookie.

| Thuộc tính | Cấu hình |
|---|---|
| HttpOnly | `true` |
| Secure | `true` khi triển khai HTTPS |
| SameSite | `Lax` |
| Path | `/` |

- Thời hạn Cookie không vượt quá thời hạn còn lại của token tương ứng.
- Xóa Cookie xác thực khi đăng xuất; không lưu token trong localStorage/sessionStorage hoặc để Frontend JavaScript truy cập.
- Bảo vệ CSRF bằng SameSite=Lax kết hợp kiểm tra Origin đối với request thay đổi trạng thái (bao gồm các POST, PUT, PATCH, DELETE). Danh sách Origin được phép cấu hình theo môi trường triển khai.

## 3. Danh sách Endpoint

| ID | Method | Endpoint | Chức năng |
|---|---|---|---|
| BE-01 | POST | `/api/v1/auth/login` | Đăng nhập |
| BE-02 | POST | `/api/v1/auth/logout` | Đăng xuất |
| BE-03 | GET | `/api/v1/users/me` | Xem thông tin cá nhân |
| BE-04 | PATCH | `/api/v1/users/me/password` | Đổi mật khẩu |
| BE-05 | POST | `/api/v1/users` | Tạo tài khoản |
| BE-06 | GET | `/api/v1/users` | Danh sách tài khoản |
| BE-07 | GET | `/api/v1/users/{user_id}` | Chi tiết tài khoản |
| BE-08 | PATCH | `/api/v1/users/{user_id}` | Cập nhật tài khoản |
| BE-09 | PATCH | `/api/v1/users/{user_id}/status` | Quản lý trạng thái |
| BE-10 | GET | `/api/v1/roles` | Danh sách Role |
| BE-10 | GET | `/api/v1/roles/{role_id}` | Chi tiết Role |
| BE-10 | POST | `/api/v1/roles` | Tạo Role |
| BE-10 | PATCH | `/api/v1/roles/{role_id}` | Cập nhật Role |
| BE-10 | DELETE | `/api/v1/roles/{role_id}` | Xóa Role |
| BE-11 | GET | `/api/v1/permissions` | Danh sách Permission |
| BE-11 | GET | `/api/v1/roles/{role_id}/permissions` | Xem Permission của Role |
| BE-11 | PUT | `/api/v1/roles/{role_id}/permissions` | Thay thế tập Permission của Role |
| Kỹ thuật | POST | `/api/v1/auth/refresh` | Làm mới Access Token |

## 4. Đặc tả chức năng

Các Endpoint sử dụng Response Envelope chung. Quy tắc xác thực, phân quyền và bảo vệ Admin tại mục 1–2 áp dụng xuyên suốt, không lặp lại ở từng chức năng.

### 4.1. BE-01 – Đăng nhập

- Endpoint: `POST /api/v1/auth/login`.
- Xác thực: Không yêu cầu.
- Body: `username`, `password`.
- Xử lý: Kiểm tra thông tin đăng nhập và trạng thái tài khoản; thu hồi Refresh Token cũ, cấp Access Token và Refresh Token mới theo mục 2; lưu hash Refresh Token, cập nhật `last_login_at` sau khi xác thực thành công.
- Kết quả: Thông tin cơ bản của tài khoản (bao gồm `must_change_password`) và Cookie xác thực; không trả token gốc trong JSON.

### 4.2. BE-02 – Đăng xuất

- Endpoint: `POST /api/v1/auth/logout`.
- Xác thực: Không yêu cầu Access Token còn hiệu lực; không cần refresh trước khi logout.
- Body: Không yêu cầu.
- Xử lý: Đọc Refresh Token từ Cookie, thu hồi bản ghi tương ứng nếu tồn tại và chưa bị thu hồi, xóa cả hai Cookie xác thực kể cả khi Refresh Token thiếu, hết hạn hoặc đã bị thu hồi.
- Kết quả: `200 OK`, `data: null`. Access Token đã cấp tuân theo giới hạn tại mục 2.1.

### 4.3. BE-03 – Xem thông tin cá nhân

- Endpoint: `GET /api/v1/users/me`.
- Xác thực: Yêu cầu Access Token hợp lệ; không yêu cầu Body.
- Xử lý: Xác định tài khoản qua Access Token và truy xuất thông tin.
- Dữ liệu trả về: `id`, `username`, `email`, `full_name`, thông tin Role, `is_active`, `must_change_password`.

### 4.4. BE-04 – Đổi mật khẩu

- Endpoint: `PATCH /api/v1/users/me/password`.
- Xác thực: Yêu cầu Access Token hợp lệ.
- Body: `current_password`, `new_password`.
- Xử lý: Xác định tài khoản qua Access Token, kiểm tra mật khẩu hiện tại, validate mật khẩu mới (8–128 ký tự, khác mật khẩu hiện tại), hash và cập nhật; đặt `must_change_password = false` và thu hồi Refresh Token trong cùng transaction. Xóa Cookie xác thực sau khi thành công, yêu cầu đăng nhập lại.
- Không nhận User ID để xác định tài khoản cần đổi mật khẩu.
- Kết quả: `200 OK`, `data: null`.

### 4.5. BE-05 – Tạo tài khoản

- Xác thực: Access Token hợp lệ; đối tượng Admin; Permission `user.create`.
- Endpoint: `POST /api/v1/users`.
- Body: `username`, `email` (không bắt buộc), `full_name`, `password`, `role_id`.
- Xử lý: Validate dữ liệu, bao gồm mật khẩu khởi tạo 8–128 ký tự; kiểm tra username duy nhất và Role tồn tại; hash mật khẩu, tạo tài khoản và ghi `created_by`.
- Mặc định `is_active = true`, `must_change_password = true`; cho phép gán Role ADMIN.
- Kết quả: Thông tin tài khoản mới, `201 Created`.

### 4.6. BE-06 – Xem danh sách tài khoản

- Xác thực: Access Token hợp lệ; đối tượng Admin; Permission `user.view`.
- Endpoint: `GET /api/v1/users`.
- Hỗ trợ tìm kiếm theo username/họ tên, lọc theo Role/trạng thái và phân trang.
- Kết quả: Danh sách tài khoản của trang hiện tại và thông tin phân trang; các trường `id`, `username`, `email`, `full_name`, thông tin Role, `is_active`, `created_at`.
- Query Parameter (đều tùy chọn): `search` (String, chuỗi con của username/full_name), `role_id` (UUID), `is_active` (Boolean), `page` (Integer, mặc định 1, tối thiểu 1), `page_size` (Integer, mặc định 20, từ 1 đến 100).
- Kết hợp bộ lọc; lọc và sắp xếp trước khi phân trang. Offset-based: `offset = (page - 1) * page_size`, `limit = page_size`.
- Sắp xếp `created_at` giảm dần, dùng `id` làm tiêu chí phụ; không hỗ trợ sort tùy chỉnh.

### 4.7. BE-07 – Xem chi tiết tài khoản

- Xác thực: Access Token hợp lệ; đối tượng Admin; Permission `user.view`.
- Endpoint: `GET /api/v1/users/{user_id}`.
- Path Parameter: `user_id` – ID tài khoản cần xem.
- Dữ liệu trả về: Các thông tin như BE-03, thêm `created_at`, `updated_at`, `last_login_at`.
- Trả `404 Not Found` nếu tài khoản không tồn tại.

### 4.8. BE-08 – Cập nhật tài khoản

- Xác thực: Access Token hợp lệ; đối tượng Admin; Permission `user.update`.
- Endpoint: `PATCH /api/v1/users/{user_id}`.
- Path Parameter: `user_id` – ID tài khoản cần cập nhật.
- Trường được cập nhật: `email`, `full_name`, `role_id`.
- Xử lý: Kiểm tra tài khoản tồn tại, validate trường được cung cấp, kiểm tra Role mới nếu thay đổi và áp dụng quy tắc bảo vệ Admin.
- Cho phép nâng USER thành ADMIN hoặc hạ Role của Admin khác theo mục 1.1. Không sửa trực tiếp trường do hệ thống quản lý; trạng thái và mật khẩu được xử lý riêng.
- Kết quả: Thông tin tài khoản sau cập nhật.

### 4.9. BE-09 – Quản lý trạng thái tài khoản

- Xác thực: Access Token hợp lệ; đối tượng Admin; Permission `user.status.manage`.
- Endpoint: `PATCH /api/v1/users/{user_id}/status`.
- Path Parameter: `user_id` – ID tài khoản mục tiêu.
- Body: `is_active` (Boolean, bắt buộc).
- Xử lý: Kiểm tra tài khoản tồn tại, validate trạng thái và quy tắc bảo vệ Admin.
  - `false`: Vô hiệu hóa tài khoản và thu hồi Refresh Token chưa bị thu hồi trong cùng transaction.
  - `true`: Kích hoạt lại, cho phép đăng nhập; không khôi phục token đã thu hồi hoặc tự động cấp token mới.
- Không xóa bản ghi, không thay đổi mật khẩu hoặc Role. Áp dụng cho cả Admin khác nếu đáp ứng mục 1.1.
- Kết quả: `200 OK`, `data: null`.
- Giới hạn hiện tại: Access Token cũ có thể được chấp nhận lại nếu tài khoản được kích hoạt trước khi token hết hạn và đáp ứng điều kiện xác thực, phân quyền và truy cập hiện tại.

### 4.10. BE-10 – Quản lý vai trò

- Xác thực: Access Token hợp lệ; đối tượng Admin; Permission `role.manage`.
- Endpoint: Năm Endpoint BE-10 tại mục 3.
- Trường tạo/cập nhật: `name`, `description`. Danh sách Role không phân trang trong MVP.
- Tên Role phải duy nhất theo Database Schema. Cho phép tạo, cập nhật, xóa Role tự tạo theo mục 1.1; bảo vệ Role mặc định và quyền quản trị. Xóa Role thành công trả `200 OK`, `data: null`.

### 4.11. BE-11 – Phân quyền

- Xác thực: Access Token hợp lệ; đối tượng Admin; Permission `permission.manage`.
- Endpoint: Ba Endpoint BE-11 tại mục 3.
- Body khi cập nhật Permission: `permission_ids` – danh sách ID Permission.
- Xử lý: Kiểm tra Role và Permission tồn tại, thay thế tập liên kết Role–Permission trong `role_permissions` bằng một transaction; áp dụng mục 1.1.
- Permission được cấp qua Role, không cấp trực tiếp cho từng User. Backend kiểm tra Permission khi thực hiện thao tác giới hạn quyền.
- Danh sách Permission không phân trang trong MVP.

### 4.12. Làm mới Access Token

- Endpoint: `POST /api/v1/auth/refresh`.
- Xác thực: Refresh Token hợp lệ; không yêu cầu Access Token hợp lệ hoặc Body.
- Xử lý (không Rotation): Đọc Refresh Token từ Cookie, hash và tra cứu Database; kiểm tra thời hạn, trạng thái thu hồi và trạng thái tài khoản; cấp Access Token mới, cập nhật `last_used_at` sau khi refresh thành công và đặt Cookie Access Token mới.
- Kết quả: `data: null`; không trả token gốc trong JSON.
- Không cấp Refresh Token mới hoặc gia hạn `expires_at`; không bỏ qua yêu cầu đổi mật khẩu khởi tạo. Khi không thể refresh do Token không hợp lệ, yêu cầu đăng nhập lại.

## 5. Chi tiết cần hoàn thiện (Pending)

- Cấu hình danh sách Origin cụ thể theo môi trường triển khai.
- BE-06: chiều sắp xếp phụ của `id` và schema metadata phân trang.
- Source code Seed Script, Pydantic Model, validation chi tiết và kiểm thử.
- API Contract: Request/Response Schema chi tiết, hoàn thiện trước khi tích hợp Frontend.
- Permission của các nhóm chức năng khác xác định theo thiết kế tương ứng.

Các chính sách nhóm A tại mục 1–4 đã thống nhất; không mở lại quyết định Rotation, thời hạn Token, Logout, CSRF, đổi mật khẩu lần đầu hoặc Seed Script chỉ vì còn chi tiết triển khai.
