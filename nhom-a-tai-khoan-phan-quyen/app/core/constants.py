ACCESS_TOKEN_TTL = 30 * 60              # 1800 giây
REFRESH_TOKEN_TTL = 7 * 24 * 60 * 60    # 604800 giây
JWT_ALGORITHM = "HS256"

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"

ROLE_ADMIN = "ADMIN"
ROLE_USER = "USER"
DEFAULT_ROLES = {ROLE_ADMIN: "Quản trị viên hệ thống", ROLE_USER: "Người dùng"}

USER_CREATE = "user.create"
USER_VIEW = "user.view"
USER_UPDATE = "user.update"
USER_STATUS_MANAGE = "user.status.manage"
ROLE_MANAGE = "role.manage"
PERMISSION_MANAGE = "permission.manage"

PERMISSIONS = {
    USER_CREATE: "Tạo tài khoản",
    USER_VIEW: "Xem danh sách và chi tiết tài khoản",
    USER_UPDATE: "Cập nhật thông tin và vai trò tài khoản",
    USER_STATUS_MANAGE: "Quản lý trạng thái tài khoản",
    ROLE_MANAGE: "Quản lý vai trò",
    PERMISSION_MANAGE: "Quản lý phân quyền",
}
ESSENTIAL_ADMIN_PERMISSIONS = frozenset(PERMISSIONS)

# Khóa advisory của PostgreSQL, tuần tự hóa các thao tác quản trị
ADMIN_LOCK_KEY = 727001
