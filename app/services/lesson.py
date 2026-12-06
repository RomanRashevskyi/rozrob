from collections.abc import Sequence

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.lesson import Lesson
from app.repositories.course import CourseRepository
from app.repositories.lesson import LessonRepository
from app.schemas.lesson import LessonCreate, LessonUpdate
from app.services.base import BaseService


class LessonService(BaseService[Lesson]):
    entity_name = "Lesson"
    repo: LessonRepository

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, LessonRepository(session))
        self.courses = CourseRepository(session)

    async def _ensure_course_exists(self, course_id: int) -> None:
        if await self.courses.get(course_id) is None:
            raise NotFoundError(f"Course with id={course_id} not found")

    async def list_for_course(
        self,
        course_id: int,
        *,
        search: str | None,
        sort_by: str,
        descending: bool,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Lesson], int]:
        await self._ensure_course_exists(course_id)
        return await self.repo.search(
            course_id=course_id,
            search=search,
            sort_by=sort_by,
            descending=descending,
            limit=limit,
            offset=offset,
        )

    async def create(self, course_id: int, data: LessonCreate) -> Lesson:
        await self._ensure_course_exists(course_id)
        order_index = (
            data.order_index
            if data.order_index is not None
            else await self.repo.next_order_index(course_id)
        )
        lesson = Lesson(
            course_id=course_id,
            title=data.title,
            content=data.content,
            order_index=order_index,
        )
        try:
            await self.repo.add(lesson)
            await self.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                f"Lesson with order_index={order_index} already exists in course id={course_id}"
            ) from exc
        return lesson

    async def update(self, lesson_id: int, data: LessonUpdate) -> Lesson:
        lesson = await self.get_or_404(lesson_id)
        changes = data.model_dump(exclude_unset=True)
        for field, value in changes.items():
            setattr(lesson, field, value)
        try:
            await self.session.flush()
            await self.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                f"Lesson with order_index={changes.get('order_index')} already exists "
                "in this course"
            ) from exc
        return lesson

    async def delete(self, lesson_id: int) -> None:
        lesson = await self.get_or_404(lesson_id)
        await self.repo.delete(lesson)
        await self.commit()
