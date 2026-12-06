from collections.abc import Sequence

from sqlalchemy import func, select

from app.models.lesson import Lesson
from app.repositories.base import BaseRepository


class LessonRepository(BaseRepository[Lesson]):
    model = Lesson
    sortable_columns = {
        "id": Lesson.id,
        "title": Lesson.title,
        "order_index": Lesson.order_index,
        "created_at": Lesson.created_at,
    }

    async def next_order_index(self, course_id: int) -> int:
        stmt = select(func.coalesce(func.max(Lesson.order_index), -1) + 1).where(
            Lesson.course_id == course_id
        )
        return await self.session.scalar(stmt) or 0

    async def material_paths(self, course_id: int) -> Sequence[str]:
        """Шляхи до файлів усіх уроків курсу (щоб прибрати їх з диска разом із курсом)."""
        stmt = select(Lesson.material_url).where(
            Lesson.course_id == course_id, Lesson.material_url.is_not(None)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def search(
        self,
        *,
        course_id: int,
        search: str | None,
        sort_by: str,
        descending: bool,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Lesson], int]:
        conditions = [Lesson.course_id == course_id]
        if search:
            conditions.append(Lesson.title.icontains(search, autoescape=True))
        return await self.paginate(
            select(Lesson),
            conditions,
            sort_by=sort_by,
            descending=descending,
            limit=limit,
            offset=offset,
        )
