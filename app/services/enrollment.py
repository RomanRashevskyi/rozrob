from collections.abc import Sequence

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models.enrollment import Enrollment
from app.models.enums import UserRole
from app.models.user import User
from app.repositories.course import CourseRepository
from app.repositories.enrollment import EnrollmentRepository
from app.schemas.enrollment import EnrollmentCreate
from app.services.base import BaseService


class EnrollmentService(BaseService[Enrollment]):
    entity_name = "Enrollment"
    repo: EnrollmentRepository

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, EnrollmentRepository(session))
        self.courses = CourseRepository(session)

    @staticmethod
    def _can_access(user: User, enrollment: Enrollment) -> bool:
        """Студент — свій запис, викладач — записи на власні курси, адмін — усі."""
        if user.role == UserRole.ADMIN:
            return True
        if user.role == UserRole.STUDENT:
            return enrollment.student_id == user.id
        if user.role == UserRole.TEACHER:
            return enrollment.course.teacher_id == user.id
        return False

    async def get_detail(self, user: User, enrollment_id: int) -> Enrollment:
        enrollment = await self.repo.get_detail(enrollment_id)
        if enrollment is None:
            raise NotFoundError(f"Enrollment with id={enrollment_id} not found")
        if not self._can_access(user, enrollment):
            raise ForbiddenError("You do not have access to this enrollment")
        return enrollment

    async def search(
        self,
        user: User,
        *,
        student_id: int | None,
        course_id: int | None,
        sort_by: str,
        descending: bool,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Enrollment], int]:
        course_owner_id: int | None = None
        if user.role == UserRole.STUDENT:
            if student_id is not None and student_id != user.id:
                raise ForbiddenError("Students can only list their own enrollments")
            student_id = user.id
        elif user.role == UserRole.TEACHER:
            course_owner_id = user.id

        return await self.repo.search(
            student_id=student_id,
            course_id=course_id,
            course_owner_id=course_owner_id,
            sort_by=sort_by,
            descending=descending,
            limit=limit,
            offset=offset,
        )

    async def create(self, student: User, data: EnrollmentCreate) -> Enrollment:
        # студент записує лише себе; роль перевірена залежністю на рівні роутера
        course = await self.courses.get(data.course_id)
        if course is None or not course.is_published:
            # неопублікований курс для студента «не існує»
            raise NotFoundError(f"Course with id={data.course_id} not found")

        if await self.repo.get_by_student_and_course(student.id, course.id):
            raise ConflictError("Student is already enrolled in this course")

        try:
            enrollment = await self.repo.add(Enrollment(student_id=student.id, course_id=course.id))
            await self.commit()
        except IntegrityError as exc:  # гонка двох однакових запитів
            await self.session.rollback()
            raise ConflictError("Student is already enrolled in this course") from exc
        return await self.get_detail(student, enrollment.id)

    async def delete(self, user: User, enrollment_id: int) -> None:
        enrollment = await self.get_detail(user, enrollment_id)  # включно з перевіркою доступу
        await self.repo.delete(enrollment)
        await self.commit()
