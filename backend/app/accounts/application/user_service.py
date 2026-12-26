import math
import uuid

from app.accounts.ports import AccountRepository

from app.accounts import constants as c
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.core.logging import logger
from app.accounts.security import hash_password, utcnow
from app.accounts.models import User
from app.accounts.schemas.user import UserCreate, UserUpdate
from app.accounts.application import guards, role_service
from app.accounts.application.auth_service import revoke_refresh_tokens


def get_user(repo: AccountRepository, user_id: uuid.UUID) -> User:
    user = repo.user(user_id)
    if user is None:
        raise NotFoundError("Không tìm thấy tài khoản")
    return user


def list_users(repo: AccountRepository, search: str | None, role_id: uuid.UUID | None,
               is_active: bool | None, page: int, page_size: int) -> dict:
    items, total = repo.search_users(search, role_id, is_active, page, page_size)
    return {
        "items": items,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total_items": total,
            "total_pages": math.ceil(total / page_size),
        },
    }


def create_user(repo: AccountRepository, actor: User, body: UserCreate) -> User:
    guards.lock_admin_operation(repo, actor, c.USER_CREATE)
    role = role_service.get_role(repo, body.role_id)
    if role.name == c.ROLE_ADMIN:
        guards.require_admin_actor(actor)
    if repo.username_exists(body.username):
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
    repo.add(user)
    repo.commit()
    repo.refresh(user)
    logger.info("user_created actor=%s user_id=%s", actor.id, user.id)
    return user


def update_user(repo: AccountRepository, actor: User, user_id: uuid.UUID, body: UserUpdate) -> User:
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise BadRequestError("Không có dữ liệu cần cập nhật")
    guards.lock_admin_operation(repo, actor, c.USER_UPDATE)
    user = get_user(repo, user_id)
    repo.refresh(user)
    if user.role.name == c.ROLE_ADMIN:
        guards.require_admin_actor(actor)

    new_role_id = changes.pop("role_id", None)
    if new_role_id is not None and new_role_id != user.role_id:
        new_role = role_service.get_role(repo, new_role_id)
        if new_role.name == c.ROLE_ADMIN:
            guards.require_admin_actor(actor)
        elif user.role.name == c.ROLE_ADMIN:
            if user.id == actor.id:
                raise ForbiddenError("Admin không được tự hạ vai trò của chính mình")
            if user.is_active and repo.other_active_admins(user.id) == 0:
                raise ConflictError("Không thể hạ vai trò Admin đang hoạt động cuối cùng")
        user.role = new_role

    for field, value in changes.items():
        setattr(user, field, value)
    user.updated_at = utcnow()
    repo.commit()
    repo.refresh(user)
    logger.info("user_updated actor=%s user_id=%s", actor.id, user.id)
    return user


def set_status(repo: AccountRepository, actor: User, user_id: uuid.UUID, is_active: bool) -> None:
    guards.lock_admin_operation(repo, actor, c.USER_STATUS_MANAGE)
    # Khóa dòng để đăng nhập đồng thời không tạo token sau khi đã vô hiệu hóa
    user = repo.lock_user(user_id)
    if user is None:
        raise NotFoundError("Không tìm thấy tài khoản")
    if user.role.name == c.ROLE_ADMIN:
        guards.require_admin_actor(actor)

    if not is_active:
        if user.id == actor.id:
            raise ForbiddenError("Không được tự vô hiệu hóa tài khoản của mình")
        if (user.is_active and user.role.name == c.ROLE_ADMIN
                and repo.other_active_admins(user.id) == 0):
            raise ConflictError("Không thể vô hiệu hóa Admin đang hoạt động cuối cùng")
        revoke_refresh_tokens(repo, user.id)

    if user.is_active != is_active:
        user.is_active = is_active
        user.updated_at = utcnow()
    repo.commit()
    logger.info("user_status actor=%s user_id=%s is_active=%s", actor.id, user_id, is_active)
