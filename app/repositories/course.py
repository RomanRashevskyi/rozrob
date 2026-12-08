from collections.abc import Sequence

from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload, selectinload

from app.models.course import Course
from app.models.enums import UserRole
from app.repositories.base import BaseRepository


class CourseRepository(BaseRepository[Course]):
    model = Course
    sortable_columns = {
        "id": Course.id,
        "title": Course.title,
        "created_at": Course.created_at,
    }

    async def get_detail(self, course_id: int) -> Course | None:
        """Курс + викладач (JOIN) + уроки (окремий IN-запит): 2 запити, без N+1."""
        stmt = (
            select(Course)
            .where(Course.id == course_id)
            .options(joinedload(Course.teacher), selectinload(Course.lessons))
            .execution_options(populate_existing=True)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def search(
        self,
        *,
        search: str | None,
        teacher_id: int | None,
        is_published: bool | None,
        viewer_role: UserRole,
        viewer_id: int,
        sort_by: str,
        descending: bool,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Course], int]:
        conditions = []

        # Видимість: адмін бачить усе, викладач — опубліковане та власні чернетки,
        # студент — лише опубліковане. Фільтр діє на рівні SQL, тому total та пагінація
        # коректні, а чужі чернетки не потрапляють навіть у вибірку.
        if viewer_role == UserRole.STUDENT:
            conditions.append(Course.is_published)
        elif viewer_role == UserRole.TEACHER:
            conditions.append(or_(Course.is_published, Course.teacher_id == viewer_id))

        if search:
            conditions.append(
                or_(
                    Course.title.icontains(search, autoescape=True),
                    Course.description.icontains(search, autoescape=True),
                )
            )
        if teacher_id is not None:
            conditions.append(Course.teacher_id == teacher_id)
        if is_published is not None:
            conditions.append(Course.is_published == is_published)

        # викладач підтягується тим самим запитом (many-to-one JOIN) — N+1 немає
        stmt = select(Course).options(joinedload(Course.teacher))
        return await self.paginate(
            stmt,
            conditions,
            sort_by=sort_by,
            descending=descending,
            limit=limit,
            offset=offset,
        )
