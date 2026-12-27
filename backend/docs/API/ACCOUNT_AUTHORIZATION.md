# Nhóm A – API quản lý tài khoản và phân quyền

Phạm vi: BE-01 đến BE-11 và Endpoint kỹ thuật làm mới Access Token. Tuân thủ [API_SPECIFICATION.md](../API_SPECIFICATION.md), `SYSTEM_SCOPE.md` và `DATABASE_SCHEMA.md`.

## 1. Quy tắc chung của nhóm

- Không hỗ trợ đăng ký công khai; Admin tạo tài khoản và cung cấp mật khẩu ban đầu.
- Hash mật khẩu bằng Argon2; không lưu mật khẩu gốc, không trả password hash hoặc Refresh Token hash trong Response.
- BE-03, BE-04 chỉ thao tác trên tài khoản hiện tại. BE-05 đến BE-11 dành cho Admin có Permission tương ứng.
- Tài khoản bị vô hiệu hóa không được đăng nhập, làm mới token hoặc truy cập API yêu cầu xác thực.
- Mọi thao tác Database phải đảm bảo tính toàn vẹn dữ liệu.
- Sử dụng Seed Script để khởi tạo Role, Permission và tài khoản Admin ban đầu; danh sách Permission chính thức vẫn cần thống nhất.

### 1.1. Bảo vệ quyền quản trị

- Hỗ trợ nhiều tài khoản ADMIN, không giới hạn số lượng ở mức nghiệp vụ; các Admin có quyền quản trị ngang nhau và được quản lý các Admin khác.
- Admin không được tự vô hiệu hóa hoặc tự hạ Role của mình.
- Luôn duy trì tối thiểu một Admin đang hoạt động và có đủ Permission quản trị thiết yếu; không vô hiệu hóa hoặc hạ Role của Admin đang hoạt động cuối cùng.
- Không xóa hoặc đổi tên Role mặc định ADMIN và USER; được sửa mô tả. Chỉ xóa Role tự tạo khi không còn tài khoản sử dụng.
- Không loại bỏ Permission quản trị thiết yếu khỏi Role ADMIN. Thay đổi Permission của Role ảnh hưởng đến mọi tài khoản mang Role đó.
- Các thao tác quản trị đồng thời không được vi phạm những quy tắc bảo vệ trên.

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
- Đăng xuất hoặc vô hiệu hóa tài khoản phải thu hồi Refresh Token tương ứng; kích hoạt lại không khôi phục token đã thu hồi.
- Rotation và Fixed/Sliding Expiration chưa chốt (xem mục 5).

### 2.3. Cookie

Cả hai token được lưu trong HttpOnly Cookie, Backend đọc token từ Cookie.

| Thuộc tính | Cấu hình |
|---|---|
| HttpOnly | `true` |
| Secure | `true` khi triển khai HTTPS |
| SameSite | `Lax` (chờ rà soát triển khai và CSRF) |
| Path | `/` |

- Thời hạn Cookie không vượt quá thời hạn còn lại của token tương ứng.
- Xóa Cookie xác thực khi đăng xuất; không lưu token trong localStorage/sessionStorage hoặc để Frontend JavaScript truy cập.
- Áp dụng bảo vệ CSRF phù hợp.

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
- Kết quả: Thông tin cơ bản của tài khoản và Cookie xác thực; không trả token gốc trong JSON.

### 4.2. BE-02 – Đăng xuất

- Endpoint: `POST /api/v1/auth/logout`.
- Xác thực: Không yêu cầu Access Token còn hiệu lực. Cho phép đăng xuất khi Access Token đã hết hạn.
- Body: Không yêu cầu.
- Xử lý: Đọc Refresh Token từ Cookie, thu hồi bản ghi tương ứng nếu có, xóa cả hai Cookie xác thực.
- Kết quả: `data: null`. Access Token đã cấp tuân theo giới hạn tại mục 2.1.

### 4.3. BE-03 – Xem thông tin cá nhân

- Endpoint: `GET /api/v1/users/me`.
- Xác thực: Bắt buộc; không yêu cầu Body.
- Xử lý: Xác định tài khoản qua Access Token và truy xuất thông tin.
- Dữ liệu trả về: `id`, `username`, `email`, `full_name`, thông tin Role, `is_active`, `must_change_password`.

### 4.4. BE-04 – Đổi mật khẩu

- Endpoint: `PATCH /api/v1/users/me/password`.
- Xác thực: Bắt buộc.
- Body: `current_password`, `new_password`.
- Xử lý: Xác định tài khoản qua Access Token, kiểm tra mật khẩu hiện tại, validate mật khẩu mới, hash và cập nhật; đặt `must_change_password = false` sau khi thành công.
- Không nhận User ID để xác định tài khoản cần đổi mật khẩu.
- Kết quả: `data: null`.

### 4.5. BE-05 – Tạo tài khoản

- Endpoint: `POST /api/v1/users`.
- Body: `username`, `email` (không bắt buộc), `full_name`, `password`, `role_id`.
- Xử lý: Validate dữ liệu, kiểm tra username duy nhất và Role tồn tại; hash mật khẩu, tạo tài khoản và ghi `created_by`.
- Mặc định `is_active = true`, `must_change_password = true`; cho phép gán Role ADMIN.
- Kết quả: Thông tin tài khoản mới, `201 Created`.

### 4.6. BE-06 – Xem danh sách tài khoản

- Endpoint: `GET /api/v1/users`.
- Hỗ trợ tìm kiếm theo username/họ tên, lọc theo Role/trạng thái và phân trang.
- Kết quả: Danh sách tài khoản và thông tin phân trang khi áp dụng.
- Tên Query Parameter và cấu trúc phân trang chưa chốt.

### 4.7. BE-07 – Xem chi tiết tài khoản

- Endpoint: `GET /api/v1/users/{user_id}`.
- Path Parameter: `user_id` – ID tài khoản cần xem.
- Dữ liệu trả về: Các thông tin như BE-03, thêm `created_at`, `updated_at`, `last_login_at`.
- Trả `404 Not Found` nếu tài khoản không tồn tại.

### 4.8. BE-08 – Cập nhật tài khoản

- Endpoint: `PATCH /api/v1/users/{user_id}`.
- Path Parameter: `user_id` – ID tài khoản cần cập nhật.
- Trường được cập nhật: `email`, `full_name`, `role_id`.
- Xử lý: Kiểm tra tài khoản tồn tại, validate trường được cung cấp, kiểm tra Role mới nếu thay đổi và áp dụng quy tắc bảo vệ Admin.
- Cho phép nâng USER thành ADMIN hoặc hạ Role của Admin khác theo mục 1.1. Không sửa trực tiếp trường do hệ thống quản lý; trạng thái và mật khẩu được xử lý riêng.
- Kết quả: Thông tin tài khoản sau cập nhật.

### 4.9. BE-09 – Quản lý trạng thái tài khoản

- Endpoint: `PATCH /api/v1/users/{user_id}/status`.
- Path Parameter: `user_id` – ID tài khoản mục tiêu.
- Body: `is_active` (Boolean, bắt buộc).
- Xử lý: Kiểm tra tài khoản tồn tại, validate trạng thái và quy tắc bảo vệ Admin.
  - `false`: Vô hiệu hóa tài khoản và thu hồi Refresh Token chưa bị thu hồi trong cùng transaction.
  - `true`: Kích hoạt lại, cho phép đăng nhập; không khôi phục token đã thu hồi hoặc tự động cấp token mới.
- Không xóa bản ghi, không thay đổi mật khẩu hoặc Role. Áp dụng cho cả Admin khác nếu đáp ứng mục 1.1.
- Kết quả: `data: null`.
- Giới hạn hiện tại: Access Token cũ có thể được chấp nhận lại nếu tài khoản được kích hoạt trước khi token hết hạn.

### 4.10. BE-10 – Quản lý vai trò

- Endpoint: Năm Endpoint BE-10 tại mục 3.
- Trường tạo/cập nhật: `name`, `description`.
- Tên Role phải duy nhất theo Database Schema. Cho phép tạo, cập nhật, xóa Role tự tạo theo mục 1.1; bảo vệ Role mặc định và quyền quản trị.

### 4.11. BE-11 – Phân quyền

- Endpoint: Ba Endpoint BE-11 tại mục 3.
- Body khi cập nhật Permission: `permission_ids` – danh sách ID Permission.
- Xử lý: Kiểm tra Role và Permission tồn tại, thay thế tập liên kết Role–Permission trong `role_permissions` bằng một transaction; áp dụng mục 1.1.
- Permission được cấp qua Role, không cấp trực tiếp cho từng User. Backend kiểm tra Permission khi thực hiện thao tác giới hạn quyền.
- Danh sách Permission chính thức và ánh xạ Role–Permission chưa chốt.

### 4.12. Làm mới Access Token

- Endpoint: `POST /api/v1/auth/refresh`.
- Xác thực: Refresh Token hợp lệ; không yêu cầu Access Token hợp lệ hoặc Body.
- Xử lý hiện tại (chưa áp dụng Rotation): Đọc Refresh Token từ Cookie, hash và tra cứu Database; kiểm tra thời hạn, trạng thái thu hồi và trạng thái tài khoản; cấp Access Token mới, cập nhật `last_used_at` sau khi refresh thành công và đặt Cookie Access Token mới.
- Kết quả: `data: null`; không trả token gốc trong JSON.
- Luồng xử lý sẽ được cập nhật nếu chốt áp dụng Rotation.

## 5. Nội dung chưa thống nhất (Pending)

| Hạng mục | Nội dung cần chốt |
|---|---|
| Refresh Token | Có áp dụng Rotation hay không; Fixed/Sliding Expiration nếu áp dụng. |
| Cookie | Rà soát SameSite và phương án CSRF theo môi trường triển khai. |
| BE-02 | Chi tiết xử lý khi Refresh Token thiếu, hết hạn hoặc bị thu hồi. |
| BE-04 | Chính sách mật khẩu mới, giới hạn truy cập khi `must_change_password = true`, thu hồi Refresh Token sau khi đổi mật khẩu. |
| BE-06 | Tên Query Parameter và cấu trúc phân trang. |
| BE-09 | Có bắt buộc vô hiệu hóa Access Token cũ và đăng nhập lại sau khi kích hoạt tài khoản không. |
| BE-11 | Danh sách Permission chính thức, ánh xạ Role–Permission và tập Permission quản trị thiết yếu. |
| API Contract | Schema Request/Response chi tiết và các cấu trúc dữ liệu chưa được xác định trong đặc tả hiện tại. |

Không xem nội dung Pending là quyết định chính thức trước khi được thống nhất.
