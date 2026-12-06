from collections.abc import Sequence
from typing import Any, ClassVar, Generic, TypeVar

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

from app.db.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """Узагальнений доступ до даних. Бізнес-логіки та commit тут немає."""

    model: type[ModelT]
    # Білий список полів сортування: ім'я з API -> колонка моделі.
    # Значення з query-параметрів ніколи не потрапляють у SQL напряму.
    sortable_columns: ClassVar[dict[str, Any]] = {}

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, obj_id: int) -> ModelT | None:
        return await self.session.get(self.model, obj_id)

    async def list(self, *, limit: int = 50, offset: int = 0) -> Sequence[ModelT]:
        stmt = select(self.model).order_by(self.model.id).limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def add(self, obj: ModelT) -> ModelT:
        self.session.add(obj)
        await self.session.flush()  # отримуємо id, транзакцію закриває сервіс
        await self.session.refresh(obj)
        return obj

    async def delete(self, obj: ModelT) -> None:
        await self.session.delete(obj)
        await self.session.flush()

    async def paginate(
        self,
        stmt: Select[Any],
        conditions: Sequence[ColumnElement[bool]],
        *,
        sort_by: str,
        descending: bool,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[ModelT], int]:
        """Фільтрація + сортування + LIMIT/OFFSET і загальний COUNT (2 запити)."""
        count_stmt = select(func.count()).select_from(self.model).where(*conditions)
        total = await self.session.scalar(count_stmt) or 0

        column = self.sortable_columns.get(sort_by, self.model.id)
        id_column = self.model.id
        # Другий ключ (id) робить порядок детермінованим, а пагінацію — стабільною.
        # Напрямок збігається з основним, тож B-tree індекс (колонка, id) читається
        # в будь-якому напрямку без окремого кроку сортування.
        order = (column.desc(), id_column.desc()) if descending else (column.asc(), id_column.asc())
        stmt = stmt.where(*conditions).order_by(*order).limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return result.scalars().all(), total
