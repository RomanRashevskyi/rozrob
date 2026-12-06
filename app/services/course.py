from sqlalchemy.ext.asyncio import AsyncSession

from app.models.course import Course
from app.repositories.course import CourseRepository
from app.services.base import BaseService


class CourseService(BaseService[Course]):
    entity_name = "Course"
    repo: CourseRepository

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, CourseRepository(session))
