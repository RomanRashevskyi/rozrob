from sqlalchemy import select

from app.models.user import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    model = User

    async def get_by_email(self, email: str) -> User | None:
        result = await self.session.execute(select(User).where(User.email == email))
        return result.scalar_one_or_none()

    async def get_by_oauth(self, provider: str, oauth_id: str) -> User | None:
        """Ідентичність зовнішнього провайдера: пара (provider, id), а не email."""
        stmt = select(User).where(User.oauth_provider == provider, User.oauth_id == oauth_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
