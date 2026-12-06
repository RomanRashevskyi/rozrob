from collections.abc import Sequence

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.models.enrollment import Enrollment
from app.models.enums import UserRole
from app.repositories.course import CourseRepository
from app.repositories.enrollment import EnrollmentRepository
from app.repositories.user import UserRepository
from app.schemas.enrollment import EnrollmentCreate
from app.services.base import BaseService


class EnrollmentService(BaseService[Enrollment]):
    entity_name = "Enrollment"
    repo: EnrollmentRepository

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, EnrollmentRepository(session))
        self.users = UserRepository(session)
        self.courses = CourseRepository(session)

    async def get_detail(self, enrollment_id: int) -> Enrollment:
        enrollment = await self.repo.get_detail(enrollment_id)
        if enrollment is None:
            raise NotFoundError(f"Enrollment with id={enrollment_id} not found")
        return enrollment

    async def search(
        self,
        *,
        student_id: int | None,
        course_id: int | None,
        sort_by: str,
        descending: bool,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Enrollment], int]:
        return await self.repo.search(
            student_id=student_id,
            course_id=course_id,
            sort_by=sort_by,
            descending=descending,
            limit=limit,
            offset=offset,
        )

    async def create(self, data: EnrollmentCreate) -> Enrollment:
        student = await self.users.get(data.student_id)
        if student is None:
            raise NotFoundError(f"User with id={data.student_id} not found")
        if student.role != UserRole.STUDENT:
            raise BusinessRuleError(f"User id={data.student_id} is not a student")

        course = await self.courses.get(data.course_id)
        if course is None:
            raise NotFoundError(f"Course with id={data.course_id} not found")
        if not course.is_published:
            raise BusinessRuleError(f"Course id={data.course_id} is not published")

        if await self.repo.get_by_student_and_course(data.student_id, data.course_id):
            raise ConflictError("Student is already enrolled in this course")

        try:
            enrollment = await self.repo.add(
                Enrollment(student_id=data.student_id, course_id=data.course_id)
            )
            await self.commit()
        except IntegrityError as exc:  # гонка двох однакових запитів
            await self.session.rollback()
            raise ConflictError("Student is already enrolled in this course") from exc
        return await self.get_detail(enrollment.id)

    async def delete(self, enrollment_id: int) -> None:
        enrollment = await self.get_or_404(enrollment_id)
        await self.repo.delete(enrollment)
        await self.commit()
