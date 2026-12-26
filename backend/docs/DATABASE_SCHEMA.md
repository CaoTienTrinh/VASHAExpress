# DATABASE_SCHEMA.md

## 1. Database Overview

Database sử dụng PostgreSQL (định hướng), gồm các nhóm:

| Nhóm | Mục đích | Trạng thái |
|---|---|---|
| Account & Authorization | Quản lý tài khoản và phân quyền | Đã thống nhất |
| Operational Database | Lưu dữ liệu đơn hàng lấy hàng và giao hàng | Đã có schema |
| Analysis & Prediction | Lưu kết quả phân tích và dự đoán ML | Chưa chốt |

## 2. Account & Authorization

Sử dụng mô hình Role-Based Access Control (RBAC):

- Mỗi User chỉ có một Role, lưu tại `users.role_id`.
- Một Role có thể được cấp nhiều Permission.
- Quyền của User được xác định thông qua Role và `role_permissions`.
- Không có public signup; tài khoản do Admin tạo.

### 2.1. Table: `users`

**Primary Key:** `id`

| Field | Type | Description |
|---|---|---|
| `id` | `UUID` | Định danh tài khoản |
| `username` | `VARCHAR(100)` | Tên đăng nhập, UNIQUE |
| `email` | `VARCHAR(255)` | Email, có thể NULL |
| `password_hash` | `TEXT` | Mật khẩu đã hash |
| `full_name` | `VARCHAR(255)` | Họ tên |
| `role_id` | `UUID` | Role của tài khoản, FK → `roles.id` |
| `is_active` | `BOOLEAN` | Trạng thái tài khoản |
| `must_change_password` | `BOOLEAN` | Yêu cầu đổi mật khẩu lần đầu |
| `created_by` | `UUID, nullable` | Admin tạo tài khoản, tham chiếu `users.id` |
| `created_at` | `TIMESTAMPTZ` | Thời điểm tạo |
| `updated_at` | `TIMESTAMPTZ` | Thời điểm cập nhật |
| `last_login_at` | `TIMESTAMPTZ` | Lần đăng nhập gần nhất |

**Notes:**
- Không lưu mật khẩu dạng văn bản.
- `must_change_password = true` yêu cầu đổi mật khẩu khởi tạo trước khi sử dụng chức năng nghiệp vụ; đặt `false` sau khi hoàn thành.
- `is_active = true`: Tài khoản đang hoạt động.
- `is_active = false`: Tài khoản đã bị vô hiệu hóa.
- Admin có thể vô hiệu hóa hoặc kích hoạt lại tài khoản bằng cách cập nhật `is_active`.
- Không xóa bản ghi tài khoản khi thay đổi trạng thái.
- Khi vô hiệu hóa tài khoản, Backend phải thu hồi Refresh Token chưa bị thu hồi của tài khoản.
- Admin khởi tạo bằng Seed Script có `created_by = NULL`, `is_active = true`, `must_change_password = true`.
- Nhiều tài khoản có thể được gán cùng một Role ADMIN.
- Không giới hạn số lượng tài khoản Admin ở mức nghiệp vụ.
- Không cho phép vô hiệu hóa hoặc thay đổi vai trò của tài khoản Admin đang hoạt động cuối cùng.

### 2.2. Table: `roles`

**Primary Key:** `id`

| Field | Type | Description |
|---|---|---|
| `id` | `UUID` | Định danh Role |
| `name` | `VARCHAR(50)` | Tên Role, ví dụ `ADMIN`, `USER` |
| `description` | `TEXT` | Mô tả |
| `created_at` | `TIMESTAMPTZ` | Thời điểm tạo |

`name` phải có ràng buộc UNIQUE.
- ADMIN và USER là hai Role mặc định của hệ thống.
- Một Role có thể được gán cho nhiều tài khoản.
- Không cho phép xóa hoặc đổi tên các Role mặc định.
- Chỉ cho phép xóa Role tự tạo khi không còn tài khoản nào được gán Role đó.

### 2.3. Table: `permissions`

**Primary Key:** `id`

| Field | Type | Description |
|---|---|---|
| `id` | `UUID` | Định danh Permission |
| `code` | `VARCHAR(100)` | Mã quyền, UNIQUE |
| `description` | `TEXT` | Mô tả quyền |

- `code` phải có ràng buộc UNIQUE.
- Danh sách Permission chính thức và ánh xạ Role–Permission được quản lý trong tài liệu API của từng nhóm; nhóm A xem `API/ACCOUNT_AUTHORIZATION.md`.

### 2.4. Table: `role_permissions`

Bảng liên kết Role và Permission.

**Primary Key:** Composite (`role_id`, `permission_id`)

| Field | Type | Description |
|---|---|---|
| `role_id` | `UUID` | FK → `roles.id` |
| `permission_id` | `UUID` | FK → `permissions.id` |

- Việc thay đổi Permission của một Role ảnh hưởng đến tất cả tài khoản được gán Role đó.
- Không cho phép loại bỏ các Permission quản trị thiết yếu của Role ADMIN.

### 2.5. Table: `refresh_tokens`

Bảng lưu thông tin Refresh Token để Backend quản lý việc cấp lại Access Token, thu hồi token và đăng xuất.

**Primary Key:** `id`

| Field | Type | Description |
|---|---|---|
| `id` | `UUID` | Định danh Refresh Token |
| `user_id` | `UUID` | Tài khoản sở hữu token, FK → `users.id` |
| `token_hash` | `CHAR(64)` | Giá trị SHA-256 hash của Refresh Token, UNIQUE; không lưu token gốc |
| `expires_at` | `TIMESTAMPTZ` | Thời điểm Refresh Token hết hạn |
| `created_at` | `TIMESTAMPTZ` | Thời điểm tạo Refresh Token |
| `last_used_at` | `TIMESTAMPTZ, nullable` | Thời điểm token được sử dụng gần nhất để làm mới Access Token |
| `revoked_at` | `TIMESTAMPTZ, nullable` | Thời điểm token bị thu hồi; NULL nghĩa là chưa bị thu hồi |

**Constraints và Indexes:**
- `id` là khóa chính, mặc định sinh bằng `gen_random_uuid()`.
- `user_id` là khóa ngoại tham chiếu `users.id`.
- `token_hash` có ràng buộc UNIQUE.
- Unique partial index trên `user_id` với điều kiện `revoked_at IS NULL`, đảm bảo mỗi tài khoản chỉ có tối đa một Refresh Token chưa bị thu hồi.
- Index trên `user_id` hỗ trợ truy vấn Refresh Token theo tài khoản.

**Quy tắc quản lý Refresh Token:**

- Database chỉ lưu `token_hash`, không lưu Refresh Token dạng văn bản gốc.
- Mỗi tài khoản có tối đa một Refresh Token chưa bị thu hồi tại một thời điểm.
- Khi đăng nhập mới, Backend thu hồi Refresh Token chưa bị thu hồi trước đó (kể cả đã hết hạn) và tạo token mới trong cùng transaction.
- Khi đăng xuất hoặc đổi mật khẩu thành công, Backend thu hồi Refresh Token tương ứng. Khi đổi mật khẩu, cập nhật mật khẩu, cờ yêu cầu đổi mật khẩu và thu hồi Token trong cùng transaction.
- Khi tài khoản bị vô hiệu hóa, Backend phải thu hồi Refresh Token chưa bị thu hồi của tài khoản.
- Khi tài khoản được kích hoạt lại, không khôi phục các Refresh Token đã bị thu hồi.
- Access Token đã được cấp không bị thu hồi trực tiếp.
- Backend vẫn phải kiểm tra trạng thái tài khoản và quyền truy cập khi xử lý các request yêu cầu xác thực.
- Thời hạn Token và cơ chế quản lý Token được quy định trong `API/ACCOUNT_AUTHORIZATION.md`.

**Lưu ý về unique partial index:** Điều kiện `revoked_at IS NULL` xác định token chưa bị thu hồi, không tự kiểm tra `expires_at`. Vì vậy, Backend cần thu hồi bản ghi Refresh Token cũ trước khi tạo bản ghi mới, kể cả khi token cũ đã hết hạn nhưng chưa được đánh dấu thu hồi.

### 2.6. Quy tắc mặc định và quản lý thời gian

**UUID:**
- Các trường `id` sử dụng kiểu `UUID` và được PostgreSQL tự động sinh giá trị bằng `DEFAULT gen_random_uuid()`.
- Áp dụng cho các bảng `users`, `roles`, `permissions` và `refresh_tokens`.
- Bảng `role_permissions` sử dụng khóa chính kết hợp (`role_id`, `permission_id`), không cần sinh UUID riêng.

**Giá trị mặc định:**
- `users.is_active`: `DEFAULT TRUE`.
- `users.must_change_password`: `DEFAULT TRUE`.

**Quản lý thời gian:**
- Các trường `created_at` và `updated_at` áp dụng `TIMESTAMPTZ NOT NULL DEFAULT NOW()` tại Database, đối với những bảng có các trường này.
- `created_at`: Tự động khởi tạo khi tạo bản ghi và không thay đổi trong các lần cập nhật sau đó.
- `updated_at`: Được Backend quản lý thông qua SQLAlchemy và phải cập nhật mỗi khi bản ghi thay đổi.
- Với các thao tác cập nhật thông thường qua SQLAlchemy ORM, sử dụng `onupdate=func.now()`.
- Với các thao tác bulk update hoặc raw SQL, cần chủ động cập nhật `updated_at`.
- `last_login_at`: Được Backend cập nhật sau khi đăng nhập thành công.

**Lưu ý:** `DEFAULT NOW()` chỉ khởi tạo giá trị khi tạo bản ghi, không tự động cập nhật `updated_at` khi bản ghi thay đổi.

### 2.7. Relationships

```text
roles (1) -------- (N) users
roles (1) -------- (N) role_permissions
permissions (1) -- (N) role_permissions
users (1) -------- (N) users [created_by]
users (1) -------- (N) refresh_tokens
```

**Ghi chú:**
- Không sử dụng bảng `user_roles` vì mỗi User chỉ có một Role.
- Mỗi User có thể có nhiều bản ghi Refresh Token trong lịch sử, nhưng chỉ được có tối đa một bản ghi chưa bị thu hồi tại một thời điểm.
- Hai bảng `auth_sessions` và `audit_logs` chưa thuộc phạm vi triển khai MVP.

## 3. Operational Database

### 3.1. Table: `pickup_orders`

**Primary Key:** `order_id`

| Field | Type | Description |
|---|---|---|
| `order_id` | `BIGINT` | Mã đơn hàng lấy hàng |
| `region_id` | `BIGINT` | Mã khu vực lấy hàng |
| `city` | `VARCHAR(100)` | Thành phố |
| `courier_id` | `BIGINT` | Mã nhân viên giao nhận |
| `accept_time` | `TEXT` | Thời điểm chấp nhận nhiệm vụ |
| `time_window_start` | `TEXT` | Bắt đầu khung giờ lấy hàng |
| `time_window_end` | `TEXT` | Kết thúc khung giờ lấy hàng |
| `lng` | `DOUBLE PRECISION` | Kinh độ địa điểm lấy hàng |
| `lat` | `DOUBLE PRECISION` | Vĩ độ địa điểm lấy hàng |
| `aoi_id` | `BIGINT` | Mã AOI |
| `aoi_type` | `BIGINT` | Loại AOI |
| `pickup_time` | `TEXT` | Thời điểm hoàn thành lấy hàng |
| `pickup_gps_time` | `TEXT` | Thời điểm GPS gần nhất lúc hoàn thành lấy hàng |
| `pickup_gps_lng` | `DOUBLE PRECISION` | Kinh độ GPS lúc hoàn thành |
| `pickup_gps_lat` | `DOUBLE PRECISION` | Vĩ độ GPS lúc hoàn thành |
| `accept_gps_time` | `TEXT` | Thời điểm GPS gần nhất lúc chấp nhận |
| `accept_gps_lng` | `DOUBLE PRECISION` | Kinh độ GPS lúc chấp nhận |
| `accept_gps_lat` | `DOUBLE PRECISION` | Vĩ độ GPS lúc chấp nhận |
| `ds` | `BIGINT` | Ngày lấy hàng |

### 3.2. Table: `delivery_orders`

**Primary Key:** `order_id`

| Field | Type | Description |
|---|---|---|
| `order_id` | `BIGINT` | Mã đơn hàng giao hàng |
| `region_id` | `BIGINT` | Mã khu vực giao hàng |
| `city` | `VARCHAR(100)` | Thành phố |
| `courier_id` | `BIGINT` | Mã nhân viên giao nhận |
| `lng` | `DOUBLE PRECISION` | Kinh độ địa điểm giao hàng |
| `lat` | `DOUBLE PRECISION` | Vĩ độ địa điểm giao hàng |
| `aoi_id` | `BIGINT` | Mã AOI |
| `aoi_type` | `BIGINT` | Loại AOI |
| `accept_time` | `TEXT` | Thời điểm chấp nhận nhiệm vụ |
| `accept_gps_time` | `TEXT` | Thời điểm GPS gần nhất lúc chấp nhận |
| `accept_gps_lng` | `DOUBLE PRECISION` | Kinh độ GPS lúc chấp nhận |
| `accept_gps_lat` | `DOUBLE PRECISION` | Vĩ độ GPS lúc chấp nhận |
| `delivery_time` | `TEXT` | Thời điểm hoàn thành giao hàng |
| `delivery_gps_time` | `TEXT` | Thời điểm GPS gần nhất lúc hoàn thành giao hàng |
| `delivery_gps_lng` | `DOUBLE PRECISION` | Kinh độ GPS lúc hoàn thành |
| `delivery_gps_lat` | `DOUBLE PRECISION` | Vĩ độ GPS lúc hoàn thành |
| `ds` | `BIGINT` | Ngày giao hàng |

**Operational Database Notes:**
- Hai bảng được ghi nhận theo schema hiện có.
- Các trường thời gian hiện sử dụng `TEXT`; chưa tự ý chuyển đổi kiểu dữ liệu.
- Schema Raw Data và Processed Data cần được đối chiếu với thiết kế chính thức từ Data Engineer.

## 4. Analysis & Prediction Database

**Status: Chưa chốt.**

Cần thống nhất với AI Engineer trước khi thiết kế bảng:

- Cấu trúc Input/Output của các bài toán ML.
- Các loại Analysis Results và Prediction Results cần lưu.
- Có cần lưu lịch sử kết quả hay không.
- Có cần lưu Model Metadata hoặc phiên bản model hay không.
- Cơ chế Backend nhận và lưu kết quả từ thành phần ML.

Chưa tự tạo schema cho nhóm này khi chưa có đặc tả ML.

## 5. Database Design Status

| Hạng mục | Trạng thái |
|---|---|
| Account & Authorization | Đã thống nhất định hướng |
| Operational Database | Đã có thiết kế bảng |
| Raw Data | Cần đối chiếu với thiết kế chính thức từ DE |
| Processed Data | Đã nhận schema sơ bộ cho nhóm Logistics Analytics; chưa chốt phương thức tích hợp |
| Analysis & Prediction | Chờ thống nhất với AI Engineer |
| Model Metadata / Prediction History | Chưa xác định nhu cầu |