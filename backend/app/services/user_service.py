"""Thực hiện truy vấn, cập nhật và quản lý trạng thái tài khoản."""
import math
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core import constants as c
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.core.logging import logger
from app.core.security import hash_password
from app.models import Role, User
from app.schemas.user import UserCreate, UserUpdate
from app.services import guards
from app.services.auth_service import revoke_refresh_tokens


def get_user(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("Không tìm thấy tài khoản")
    return user


def _get_role(db: Session, role_id: uuid.UUID) -> Role:
    role = db.get(Role, role_id)
    if role is None:
        raise NotFoundError("Không tìm thấy vai trò")
    return role


def list_users(db: Session, search: str | None, role_id: uuid.UUID | None,
               is_active: bool | None, page: int, page_size: int) -> dict:
    """Dùng cùng bộ lọc cho truy vấn tổng số và truy vấn dữ liệu của trang."""
    conditions = []
    if search:
        conditions.append(or_(
            User.username.icontains(search, autoescape=True),
            User.full_name.icontains(search, autoescape=True),
        ))
    if role_id is not None:
        conditions.append(User.role_id == role_id)
    if is_active is not None:
        conditions.append(User.is_active.is_(is_active))

    total = db.scalar(select(func.count(User.id)).where(*conditions)) or 0
    items = db.scalars(
        select(User)
        .where(*conditions)
        .order_by(User.created_at.desc(), User.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": items,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total_items": total,
            "total_pages": math.ceil(total / page_size),
        },
    }


def create_user(db: Session, actor: User, body: UserCreate) -> User:
    """Tạo tài khoản đang hoạt động và yêu cầu đổi mật khẩu ở lần đăng nhập đầu."""
    guards.lock_admin_operation(db, actor, c.USER_CREATE)
    role = _get_role(db, body.role_id)
    if db.scalar(select(User.id).where(User.username == body.username)):
        raise ConflictError("Username đã tồn tại")
    user = User(
        username=body.username,
        email=body.email,
        full_name=body.full_name,
        password_hash=hash_password(body.password),
        role=role,
        is_active=True,
        must_change_password=True,
        created_by=actor.id,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("user_created actor=%s user_id=%s", actor.id, user.id)
    return user


def update_user(db: Session, actor: User, user_id: uuid.UUID, body: UserUpdate) -> User:
    """Cập nhật các trường được gửi và bảo vệ vai trò của Admin đang hoạt động cuối cùng."""
    # Chỉ lấy trường client gửi để PATCH giữ nguyên các trường bị bỏ qua.
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise BadRequestError("Không có dữ liệu cần cập nhật")
    guards.lock_admin_operation(db, actor, c.USER_UPDATE)
    user = get_user(db, user_id)
    db.refresh(user)

    new_role_id = changes.pop("role_id", None)
    if new_role_id is not None and new_role_id != user.role_id:
        new_role = _get_role(db, new_role_id)
        if user.role.name == c.ROLE_ADMIN:
            if user.id == actor.id:
                raise ForbiddenError("Admin không được tự hạ vai trò của chính mình")
            if user.is_active and guards.count_other_active_admins(db, user) == 0:
                raise ConflictError("Không thể hạ vai trò Admin đang hoạt động cuối cùng")
        user.role = new_role

    for field, value in changes.items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    logger.info("user_updated actor=%s user_id=%s", actor.id, user.id)
    return user


def set_status(db: Session, actor: User, user_id: uuid.UUID, is_active: bool) -> None:
    """Đổi trạng thái tài khoản và thu hồi refresh token khi vô hiệu hóa."""
    guards.lock_admin_operation(db, actor, c.USER_STATUS_MANAGE)
    # Khóa dòng để đăng nhập đồng thời không tạo token sau khi đã vô hiệu hóa
    user = db.scalar(
        select(User).where(User.id == user_id)
        .with_for_update(key_share=True).execution_options(populate_existing=True)
    )
    if user is None:
        raise NotFoundError("Không tìm thấy tài khoản")

    if not is_active:
        if user.id == actor.id:
            raise ForbiddenError("Không được tự vô hiệu hóa tài khoản của mình")
        if (user.is_active and user.role.name == c.ROLE_ADMIN
                and guards.count_other_active_admins(db, user) == 0):
            raise ConflictError("Không thể vô hiệu hóa Admin đang hoạt động cuối cùng")
        revoke_refresh_tokens(db, user.id)

    if user.is_active != is_active:
        user.is_active = is_active
    db.commit()
    logger.info("user_status actor=%s user_id=%s is_active=%s", actor.id, user_id, is_active)
