# SYSTEM_SCOPE.md

# 1. Overview

Tài liệu này xác định phạm vi chức năng của hệ thống trong giai đoạn phát triển hiện tại, tập trung vào các nghiệp vụ Backend cần cung cấp cho Frontend và các thành phần liên quan.

Phạm vi chức năng được tổ chức thành các nhóm nghiệp vụ, mỗi chức năng có mã định danh riêng để thuận tiện cho việc theo dõi, triển khai và đối chiếu với tài liệu thiết kế API.

Tài liệu này mô tả **hệ thống cần thực hiện những chức năng gì**, không đi sâu vào thiết kế cơ sở dữ liệu, cấu trúc API hoặc chi tiết triển khai kỹ thuật.

# 2. Functional Scope

Theo tài liệu định hướng chức năng hiện tại, hệ thống được tổ chức thành 6 nhóm nghiệp vụ. Nội dung chi tiết hiện có trong tài liệu bao gồm các nhóm A, B, C và F như bên dưới.

## 2.1. Account Management & Authorization

**Nhóm A – Quản lý tài khoản và phân quyền**

Nhóm chức năng này quản lý tài khoản người dùng, xác thực đăng nhập và kiểm soát quyền truy cập vào các chức năng của hệ thống.

| ID | Chức năng | Mô tả |
|---|---|---|
| BE-01 | Đăng nhập | Người dùng đăng nhập bằng tài khoản được cấp. |
| BE-02 | Đăng xuất | Người dùng đăng xuất khỏi hệ thống. |
| BE-03 | Xem thông tin cá nhân | Người dùng xem thông tin tài khoản hiện tại. |
| BE-04 | Đổi mật khẩu | Người dùng thay đổi mật khẩu của chính tài khoản đang đăng nhập; bắt buộc đổi mật khẩu khởi tạo trong lần đăng nhập đầu tiên. |
| BE-05 | Tạo tài khoản | Admin tạo tài khoản mới và gán vai trò phù hợp, bao gồm vai trò ADMIN. |
| BE-06 | Xem danh sách tài khoản | Admin xem danh sách tài khoản trong hệ thống. |
| BE-07 | Xem chi tiết tài khoản | Admin xem thông tin chi tiết của một tài khoản. |
| BE-08 | Cập nhật tài khoản | Admin cập nhật thông tin và vai trò của tài khoản trong hệ thống. |
| BE-09 | Quản lý trạng thái tài khoản | Admin vô hiệu hóa hoặc kích hoạt lại tài khoản trong hệ thống. |
| BE-10 | Quản lý vai trò | Admin quản lý vai trò người dùng. |
| BE-11 | Phân quyền | Kiểm soát quyền truy cập chức năng dựa trên các quyền được cấp thông qua vai trò của người dùng. |

**Quy tắc phân quyền:**

- Hệ thống không cung cấp chức năng đăng ký tài khoản công khai.
- Admin có quyền quản lý tài khoản của người dùng khác, bao gồm tạo, xem, cập nhật, vô hiệu hóa và kích hoạt lại tài khoản.
- Trong nhóm chức năng Quản lý tài khoản và phân quyền, người dùng thông thường chỉ được đăng nhập, đăng xuất, xem thông tin cá nhân và đổi mật khẩu.
- Quyền truy cập các nhóm chức năng khác được xác định dựa trên Permission được cấp thông qua Role.
- Việc quản lý vai trò và phân quyền chỉ dành cho Admin.
- Tài khoản bị vô hiệu hóa không được phép đăng nhập hoặc truy cập các chức năng yêu cầu xác thực.
- Tài khoản được kích hoạt lại có thể tiếp tục đăng nhập và sử dụng các chức năng theo quyền được cấp.

**Quy tắc nghiệp vụ:**
- Tất cả tài khoản phải đổi mật khẩu khởi tạo trước khi sử dụng chức năng nghiệp vụ. Sau khi đổi mật khẩu thành công phải đăng nhập lại.
- Trước khi hoàn thành yêu cầu đổi mật khẩu khởi tạo, người dùng chỉ được quản lý phiên đăng nhập, xem thông tin cá nhân và đổi mật khẩu; không được sử dụng chức năng nghiệp vụ.
- Hệ thống cho phép nhiều tài khoản được gán Role ADMIN.
- Các tài khoản Admin có quyền quản trị ngang nhau.
- Admin có thể tạo và quản lý các tài khoản Admin khác.
- Admin không được tự vô hiệu hóa hoặc tự hạ vai trò của chính mình.
- Không cho phép vô hiệu hóa hoặc thay đổi vai trò của tài khoản Admin đang hoạt động cuối cùng.
- Hệ thống phải luôn duy trì tối thiểu một tài khoản Admin đang hoạt động và có đủ quyền quản trị.

**Các vai trò mặc định:**
- `ADMIN`: Quản trị hệ thống.
- `USER`: Người dùng thông thường.

## 2.2. Logistics Dashboard

**Nhóm B – Dashboard tổng quan hoạt động giao nhận**

Nhóm chức năng này cung cấp các chỉ số thống kê và thông tin tổng quan về hoạt động giao hàng, lấy hàng, hỗ trợ người dùng theo dõi tình hình vận hành.

| ID | Chức năng | Mô tả |
|---|---|---|
| BE-12 | Tổng quan hoạt động giao nhận | Cung cấp các chỉ số tổng quan về hoạt động giao nhận. |
| BE-13 | Thống kê số lượng giao nhận | Thống kê tổng số đơn hoặc tác vụ giao hàng và lấy hàng. |
| BE-14 | Thống kê hoạt động theo thời gian | Thống kê số lượng giao nhận theo ngày, giờ hoặc khoảng thời gian. |
| BE-15 | Thống kê hoạt động theo khu vực | Thống kê số lượng giao nhận theo thành phố và khu vực. |
| BE-16 | Thống kê shipper | Thống kê tổng số shipper tham gia và mức độ hoạt động. |
| BE-17 | Bộ lọc Dashboard | Hỗ trợ lọc dữ liệu theo thời gian, khu vực và loại hoạt động. |

## 2.3. Logistics Analytics

**Nhóm C – Phân tích hoạt động giao nhận**

Nhóm chức năng này tập trung phân tích dữ liệu hoạt động giao nhận nhằm tìm hiểu xu hướng, đặc điểm vận hành và sự khác biệt giữa các nghiệp vụ giao hàng và lấy hàng.

| ID | Chức năng | Mô tả |
|---|---|---|
| BE-18 | Phân tích theo thời gian | Phân tích xu hướng giao nhận theo ngày, giờ. |
| BE-19 | Phân tích theo khu vực | So sánh hoạt động giữa các khu vực. |
| BE-20 | Phân tích hoạt động shipper | Thống kê số lượng tác vụ và thời gian xử lý của shipper. |
| BE-21 | Phân tích thời gian giao hàng | Phân tích thời gian xử lý các tác vụ giao hàng. |
| BE-22 | Phân tích thời gian lấy hàng | Phân tích thời gian xử lý các tác vụ lấy hàng. |
| BE-23 | Phân tích khung giờ lấy hàng | Đánh giá mức độ đáp ứng khung giờ thời gian yêu cầu. |
| BE-24 | Phân tích phân bố không gian | Trực quan hóa mật độ hoạt động giao nhận theo vị trí. |
| BE-25 | So sánh hoạt động giao hàng và lấy hàng | So sánh đặc điểm hoạt động giữa hai nghiệp vụ giao hàng và lấy hàng. |

Kết quả của nhóm chức năng này được Backend cung cấp để Frontend hiển thị và trực quan hóa.

## 2.4. System Support

**Nhóm F – Chức năng hỗ trợ hệ thống**

Nhóm chức năng này cung cấp các thành phần kỹ thuật nền tảng nhằm đảm bảo Backend hoạt động ổn định, thống nhất và thuận tiện trong quá trình tích hợp.

| ID | Chức năng | Mô tả |
|---|---|---|
| BE-26 | Kiểm tra dữ liệu request | Validate dữ liệu đầu vào API. |
| BE-27 | Chuẩn hóa response | Thống nhất định dạng phản hồi từ Backend. |
| BE-28 | Xử lý lỗi | Xử lý lỗi nghiệp vụ, truy vấn và tích hợp ML. |
| BE-29 | Logging | Ghi nhận hoạt động và lỗi hệ thống. |
| BE-30 | API Documentation | Cung cấp tài liệu API. |
| BE-31 | Health Check | Kiểm tra trạng thái Backend và các kết nối phụ thuộc. |

# 3. Database Scope

Database được sử dụng để lưu trữ và cung cấp dữ liệu phục vụ các nghiệp vụ của hệ thống.

Phạm vi thiết kế database được quản lý riêng trong tài liệu `DATABASE_SCHEMA.md`.

Tình trạng tài liệu database hiện tại:

- **Account & Authorization Database:** Đã có thiết kế các bảng phục vụ quản lý tài khoản, vai trò và phân quyền.
- **Operational Database:** Đã có thiết kế
- **Các cấu trúc dữ liệu phục vụ Dashboard và Analytics:** Cần được xác định dựa trên dữ liệu nghiệp vụ và thiết kế database liên quan.

# 4. Scope Boundaries

Để duy trì phạm vi triển khai rõ ràng, các nội dung chưa được đặc tả trong tài liệu chức năng hiện tại không được mặc định là chức năng đã thống nhất hoặc đã nằm trong phạm vi triển khai.

Cụ thể:

- Các chức năng thuộc những nhóm nghiệp vụ chưa có mô tả chi tiết sẽ được bổ sung khi có tài liệu thống nhất.
- Chi tiết tích hợp Machine Learning, bao gồm cách thức giao tiếp, dữ liệu đầu vào và kết quả đầu ra, cần được làm rõ trong quá trình phối hợp với AI Engineer.
- Các chức năng hoặc yêu cầu mới phát sinh cần được xem xét và cập nhật vào tài liệu trước khi triển khai.

# 5. Scope Dependencies

Một số nhóm chức năng có sự phụ thuộc và cần phối hợp giữa các thành viên trong dự án.

| Nhóm chức năng | Thành phần phối hợp | Nội dung phối hợp |
|---|---|---|
| Account Management & Authorization | Backend, Frontend | API xác thực, quản lý tài khoản và phân quyền. |
| Logistics Dashboard | Backend, Frontend, DE | Nguồn dữ liệu, chỉ số thống kê, bộ lọc và cách hiển thị. |
| Logistics Analytics | Backend, DE, Frontend | Dữ liệu đầu vào, logic phân tích và cách trực quan hóa kết quả. |
| Machine Learning Integration | Backend, AI Engineer | Sẽ xác định chi tiết khi thống nhất phương án tích hợp ML. |
| System Support | Backend | Các thành phần kỹ thuật nền tảng của Backend. |

# 6. Scope Management

Tài liệu này được sử dụng làm cơ sở xác định phạm vi chức năng và theo dõi quá trình triển khai Backend.

Các nguyên tắc cập nhật:

- Chỉ bổ sung chức năng khi đã có yêu cầu hoặc thống nhất rõ ràng.
- Giữ nguyên mã định danh chức năng khi cập nhật mô tả hoặc điều chỉnh triển khai.
- Những nội dung chưa được thống nhất cần được ghi nhận là chưa xác định, không tự mặc định thành yêu cầu chính thức.
- Khi có thay đổi về phạm vi chức năng, cần cập nhật tài liệu này và các tài liệu liên quan.