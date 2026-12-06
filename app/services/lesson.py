from sqlalchemy.ext.asyncio import AsyncSession

from app.models.lesson import Lesson
from app.repositories.lesson import LessonRepository
from app.services.base import BaseService


class LessonService(BaseService[Lesson]):
    entity_name = "Lesson"
    repo: LessonRepository

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, LessonRepository(session))
