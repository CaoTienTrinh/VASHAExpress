# Bảng nhận việc Backend

Mỗi dòng mở một phiếu chức năng. Cột đầu việc là đề xuất dựa trên source hiện có. Người nhận cập nhật trực tiếp phiếu của mình để tránh nhiều thành viên cùng sửa bảng này. Chưa có danh sách nhân sự nên các vai trò đều để trống.

## Cách nhận và bàn giao

1. Chọn một phiếu, kiểm tra trạng thái và người phụ trách trước khi nhận. Ghi tên người triển khai, người review, người kiểm thử và liên kết ticket.
2. Chuyển trạng thái từ **Chưa bắt đầu** sang **Đang làm**, **Chờ duyệt**, rồi **Hoàn tất**. Nếu bị chặn, ghi lý do và người cần phối hợp.
3. Dùng một nhánh riêng cho từng tác vụ. Ghi tên nhánh ở phiếu. Đối với file dùng chung, thống nhất người chỉnh sửa trước khi bắt đầu.
4. Người kiểm thử ghi kết quả thực tế, commit và bằng chứng đã che thông tin nhạy cảm. Không đánh dấu đạt nếu test bị bỏ qua.

## Chọn việc theo chuyên môn

- **Backend và PostgreSQL** có thể nhận phần kiểm thử tài khoản hoặc thiết kế hợp đồng đơn hàng.
- **Backend và DE** có thể nhận từng báo cáo độc lập. Khi thay đổi DTO chung của hai báo cáo thời lượng, kiểm tra cả BE-21 và BE-22.
- **Người review** đối chiếu quyền, lỗi và dữ liệu trả về. **Người kiểm thử** thực hiện các ca trong phiếu và bổ sung trường hợp thiếu.

## 01 - Tài khoản

Đã có triển khai. Ưu tiên kiểm chứng và bổ sung phần còn thiếu.

| Phiếu chức năng | Đầu việc đề xuất |
|---|---|
| [Đăng nhập và phiên](01%20-%20T%C3%A0i%20kho%E1%BA%A3n/auth/README.md) | Kiểm tra vòng đời cookie khi đăng nhập lại và đăng xuất. |
| [Hồ sơ và đổi mật khẩu](01%20-%20T%C3%A0i%20kho%E1%BA%A3n/profile/README.md) | Kiểm tra luồng đổi mật khẩu bắt buộc và đăng nhập lại. |
| [Quản lý tài khoản](01%20-%20T%C3%A0i%20kho%E1%BA%A3n/users/README.md) | Kiểm tra phân trang, bộ lọc và giới hạn trường được sửa. |
| [Trạng thái tài khoản](01%20-%20T%C3%A0i%20kho%E1%BA%A3n/status/README.md) | Kiểm tra khóa tài khoản và thu hồi phiên. |
| [BE-10 · Vai trò](01%20-%20T%C3%A0i%20kho%E1%BA%A3n/roles/README.md) | Kiểm tra vòng đời vai trò và ràng buộc xóa. |
| [BE-11 · Phân quyền](01%20-%20T%C3%A0i%20kho%E1%BA%A3n/permissions/README.md) | Đối chiếu quyền quản trị tối thiểu và quyền của vai trò tự tạo. |

## 02 - Đơn hàng

Có bảng SQL, đang chờ đặc tả. Chưa gán mã nghiệp vụ.

| Phiếu chức năng | Đầu việc đề xuất |
|---|---|
| [Đơn lấy hàng](02%20-%20%C4%90%C6%A1n%20h%C3%A0ng/pickup/README.md) | Chốt nguồn dữ liệu, quyền đọc và quy ước thời gian cho time_window_start, time_window_end, pickup_time. |
| [Đơn giao hàng](02%20-%20%C4%90%C6%A1n%20h%C3%A0ng/delivery/README.md) | Chốt nguồn dữ liệu, quyền đọc và quy ước thời gian cho accept_time, delivery_time, delivery_gps_time. |

## 03 - Báo cáo giao nhận

Đã có triển khai. Ưu tiên kiểm chứng và bổ sung phần còn thiếu.

| Phiếu chức năng | Đầu việc đề xuất |
|---|---|
| [BE-18 · Xu hướng thời gian](03%20-%20B%C3%A1o%20c%C3%A1o%20giao%20nh%E1%BA%ADn/time-trend/README.md) | Đối chiếu peak_hour với hourly. |
| [BE-19 · Khu vực](03%20-%20B%C3%A1o%20c%C3%A1o%20giao%20nh%E1%BA%ADn/regions/README.md) | Kiểm tra giới hạn vùng và tổng theo thành phố. |
| [BE-20 · Người giao nhận](03%20-%20B%C3%A1o%20c%C3%A1o%20giao%20nh%E1%BA%ADn/couriers/README.md) | Kiểm tra thứ tự xếp hạng và phạm vi summary. |
| [BE-21 · Thời lượng giao hàng](03%20-%20B%C3%A1o%20c%C3%A1o%20giao%20nh%E1%BA%ADn/delivery-duration/README.md) | Xác nhận phạm vi lọc loại địa điểm và số tác vụ hợp lệ. |
| [BE-22 · Thời lượng lấy hàng](03%20-%20B%C3%A1o%20c%C3%A1o%20giao%20nh%E1%BA%ADn/pickup-duration/README.md) | Kiểm tra mã BE-22 để tránh nhầm với giao hàng. |
| [BE-23 · Tỷ lệ lấy hàng đúng hẹn](03%20-%20B%C3%A1o%20c%C3%A1o%20giao%20nh%E1%BA%ADn/pickup-sla/README.md) | Đối chiếu lượt sớm, đúng khung giờ và quá hạn. |
| [BE-24 · Mật độ không gian](03%20-%20B%C3%A1o%20c%C3%A1o%20giao%20nh%E1%BA%ADn/spatial-density/README.md) | Kiểm tra số ô, tọa độ và ngưỡng số tác vụ. |
| [BE-25 · So sánh giao và lấy](03%20-%20B%C3%A1o%20c%C3%A1o%20giao%20nh%E1%BA%ADn/compare-modes/README.md) | So sánh tỷ trọng hai loại tác vụ theo thành phố. |

[Mẫu phiếu mới](Mẫu%20chức%20năng.md) · [Quy ước CRUD](../report/09%20-%20CRUD%20dùng%20chung%20và%20phân%20công%20chức%20năng.md) · [Sổ tay Backend](../report/01%20-%20Mục%20lục.md)
