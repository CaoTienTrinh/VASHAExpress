"""Khởi tạo vai trò, quyền và Admin đầu tiên. Chạy lại nhiều lần được."""
from sqlalchemy import select

from app.core import constants as c
from app.core.config import SeedSettings
from app.core.security import hash_password
from app.db.session import AccountSessionLocal
from app.models import Permission, Role, User


def main() -> None:
    """Bổ sung vai trò và quyền còn thiếu, rồi tạo Admin đầu tiên nếu chưa có tài khoản mang vai trò này."""
    settings = SeedSettings()
    with AccountSessionLocal() as db:
        roles = {}
        for name, description in c.DEFAULT_ROLES.items():
            role = db.scalar(select(Role).where(Role.name == name))
            if role is None:
                role = Role(name=name, description=description)
                db.add(role)
            roles[name] = role

        permissions = []
        for code, description in c.PERMISSIONS.items():
            permission = db.scalar(select(Permission).where(Permission.code == code))
            if permission is None:
                permission = Permission(code=code, description=description)
                db.add(permission)
            permissions.append(permission)
        # Ghi vai trò và quyền mới trong transaction hiện tại trước khi tạo các liên kết.
        db.flush()

        admin_role = roles[c.ROLE_ADMIN]
        for permission in permissions:
            if permission not in admin_role.permissions:
                admin_role.permissions.append(permission)

        has_admin = db.scalar(select(User.id).where(User.role_id == admin_role.id).limit(1))
        if not has_admin:
            password = settings.seed_admin_password or ""
            if not 8 <= len(password) <= 128:
                raise SystemExit("SEED_ADMIN_PASSWORD phải dài từ 8 đến 128 ký tự")
            if db.scalar(select(User.id).where(User.username == settings.seed_admin_username)):
                raise SystemExit("SEED_ADMIN_USERNAME đã được dùng cho tài khoản khác")
            db.add(User(
                username=settings.seed_admin_username,
                full_name="Quản trị viên",
                password_hash=hash_password(password),
                role=admin_role,
                is_active=True,
                must_change_password=True,
                created_by=None,
            ))
        db.commit()
    print("Seed hoàn tất")


if __name__ == "__main__":
    main()
