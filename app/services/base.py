from collections.abc import Sequence
from typing import Generic, TypeVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.db.base import Base
from app.repositories.base import BaseRepository

ModelT = TypeVar("ModelT", bound=Base)


class BaseService(Generic[ModelT]):
    """Бізнес-логіка та межі транзакції (commit/rollback) живуть тут."""

    entity_name: str = "Resource"

    def __init__(self, session: AsyncSession, repository: BaseRepository[ModelT]) -> None:
        self.session = session
        self.repo = repository

    async def get_or_404(self, obj_id: int) -> ModelT:
        obj = await self.repo.get(obj_id)
        if obj is None:
            raise NotFoundError(f"{self.entity_name} with id={obj_id} not found")
        return obj

    async def list(self, *, limit: int = 50, offset: int = 0) -> Sequence[ModelT]:
        return await self.repo.list(limit=limit, offset=offset)

    async def commit(self) -> None:
        await self.session.commit()
