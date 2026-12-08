from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError
from app.models.enums import UserRole
from app.models.user import User
from app.repositories.user import UserRepository
from app.services.base import BaseService


class UserService(BaseService[User]):
    entity_name = "User"
    repo: UserRepository

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, UserRepository(session))

    async def change_role(self, admin: User, user_id: int, role: UserRole) -> User:
        """Лише для адміністраторів (перевіряє залежність). Свою роль змінити не можна —
        щоб випадково не залишити систему без адміністратора."""
        if admin.id == user_id:
            raise ConflictError("You cannot change your own role")
        user = await self.get_or_404(user_id)
        user.role = role
        await self.commit()
        return user
