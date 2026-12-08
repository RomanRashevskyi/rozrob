from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.models.course import Course
from app.models.enrollment import Enrollment
from app.repositories.base import BaseRepository


class EnrollmentRepository(BaseRepository[Enrollment]):
    model = Enrollment
    sortable_columns = {
        "id": Enrollment.id,
        "enrolled_at": Enrollment.enrolled_at,
    }

    async def get_detail(self, enrollment_id: int) -> Enrollment | None:
        stmt = (
            select(Enrollment)
            .where(Enrollment.id == enrollment_id)
            .options(joinedload(Enrollment.student), joinedload(Enrollment.course))
            .execution_options(populate_existing=True)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_student_and_course(self, student_id: int, course_id: int) -> Enrollment | None:
        stmt = select(Enrollment).where(
            Enrollment.student_id == student_id, Enrollment.course_id == course_id
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def search(
        self,
        *,
        student_id: int | None,
        course_id: int | None,
        course_owner_id: int | None,
        sort_by: str,
        descending: bool,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Enrollment], int]:
        conditions = []
        if student_id is not None:
            conditions.append(Enrollment.student_id == student_id)
        if course_id is not None:
            conditions.append(Enrollment.course_id == course_id)
        if course_owner_id is not None:  # викладач бачить лише записи на власні курси
            owned_courses = select(Course.id).where(Course.teacher_id == course_owner_id)
            conditions.append(Enrollment.course_id.in_(owned_courses))

        # студент і курс — в одному запиті разом зі списком записів
        stmt = select(Enrollment).options(
            joinedload(Enrollment.student), joinedload(Enrollment.course)
        )
        return await self.paginate(
            stmt,
            conditions,
            sort_by=sort_by,
            descending=descending,
            limit=limit,
            offset=offset,
        )
