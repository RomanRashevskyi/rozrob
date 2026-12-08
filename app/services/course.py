from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.permissions import can_view_course, ensure_can_manage_course
from app.models.course import Course
from app.models.user import User
from app.repositories.course import CourseRepository
from app.repositories.lesson import LessonRepository
from app.schemas.course import CourseCreate, CourseUpdate
from app.services.base import BaseService
from app.services.storage import FileStorage


class CourseService(BaseService[Course]):
    entity_name = "Course"
    repo: CourseRepository

    def __init__(self, session: AsyncSession, storage: FileStorage | None = None) -> None:
        super().__init__(session, CourseRepository(session))
        self.lessons = LessonRepository(session)
        self.storage = storage or FileStorage()

    async def get_detail(self, user: User, course_id: int) -> Course:
        """Чужа чернетка для користувача «не існує» (404), а не «заборонена» (403)."""
        course = await self.repo.get_detail(course_id)
        if course is None or not can_view_course(user, course):
            raise NotFoundError(f"Course with id={course_id} not found")
        return course

    async def _get_manageable(self, user: User, course_id: int) -> Course:
        """404 — якщо курсу немає або він прихований; 403 — якщо видимий, але не ваш."""
        course = await self.get_or_404(course_id)
        if not can_view_course(user, course):
            raise NotFoundError(f"Course with id={course_id} not found")
        ensure_can_manage_course(user, course.teacher_id)
        return course

    async def search(
        self,
        user: User,
        *,
        search: str | None,
        teacher_id: int | None,
        is_published: bool | None,
        sort_by: str,
        descending: bool,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Course], int]:
        return await self.repo.search(
            search=search,
            teacher_id=teacher_id,
            is_published=is_published,
            viewer_role=user.role,
            viewer_id=user.id,
            sort_by=sort_by,
            descending=descending,
            limit=limit,
            offset=offset,
        )

    async def create(self, user: User, data: CourseCreate) -> Course:
        # автор — завжди поточний користувач; роль перевірена залежністю на рівні роутера
        course = await self.repo.add(Course(teacher_id=user.id, **data.model_dump()))
        await self.commit()
        return await self.get_detail(user, course.id)

    async def update(self, user: User, course_id: int, data: CourseUpdate) -> Course:
        course = await self._get_manageable(user, course_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(course, field, value)
        await self.commit()
        return await self.get_detail(user, course_id)

    async def delete(self, user: User, course_id: int) -> None:
        course = await self._get_manageable(user, course_id)
        material_paths = await self.lessons.material_paths(course_id)
        await self.repo.delete(course)
        await self.commit()
        for path in material_paths:  # файли видаляємо лише після успішного commit
            await self.storage.delete(path)
