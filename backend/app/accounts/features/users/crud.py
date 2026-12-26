from app.accounts.models import User
from app.persistence.crud import BaseCrud


class UserCrud(BaseCrud[User]):
    __slots__ = ()
    model = User
    writable = frozenset({"full_name", "email"})


# One immutable helper per process. Never store a request or Session here.
users = UserCrud()
