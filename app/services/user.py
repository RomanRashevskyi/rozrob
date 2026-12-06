from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.repositories.user import UserRepository
from app.services.base import BaseService


class UserService(BaseService[User]):
    entity_name = "User"
    repo: UserRepository

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, UserRepository(session))
