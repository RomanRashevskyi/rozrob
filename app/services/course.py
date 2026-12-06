from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessRuleError, NotFoundError
from app.models.course import Course
from app.models.enums import UserRole
from app.repositories.course import CourseRepository
from app.repositories.lesson import LessonRepository
from app.repositories.user import UserRepository
from app.schemas.course import CourseCreate, CourseUpdate
from app.services.base import BaseService
from app.services.storage import FileStorage


class CourseService(BaseService[Course]):
    entity_name = "Course"
    repo: CourseRepository

    def __init__(self, session: AsyncSession, storage: FileStorage | None = None) -> None:
        super().__init__(session, CourseRepository(session))
        self.users = UserRepository(session)
        self.lessons = LessonRepository(session)
        self.storage = storage or FileStorage()

    async def get_detail(self, course_id: int) -> Course:
        course = await self.repo.get_detail(course_id)
        if course is None:
            raise NotFoundError(f"Course with id={course_id} not found")
        return course

    async def search(
        self,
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
            sort_by=sort_by,
            descending=descending,
            limit=limit,
            offset=offset,
        )

    async def create(self, data: CourseCreate) -> Course:
        teacher = await self.users.get(data.teacher_id)
        if teacher is None:
            raise NotFoundError(f"User with id={data.teacher_id} not found")
        if teacher.role not in (UserRole.TEACHER, UserRole.ADMIN):
            raise BusinessRuleError(
                f"User id={data.teacher_id} cannot own courses: role must be 'teacher' or 'admin'"
            )

        course = await self.repo.add(Course(**data.model_dump()))
        await self.commit()
        return await self.get_detail(course.id)

    async def update(self, course_id: int, data: CourseUpdate) -> Course:
        course = await self.get_or_404(course_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(course, field, value)
        await self.commit()
        return await self.get_detail(course_id)

    async def delete(self, course_id: int) -> None:
        course = await self.get_or_404(course_id)
        material_paths = await self.lessons.material_paths(course_id)
        await self.repo.delete(course)
        await self.commit()
        for path in material_paths:  # файли видаляємо лише після успішного commit
            await self.storage.delete(path)
