from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enrollment import Enrollment
from app.repositories.enrollment import EnrollmentRepository
from app.services.base import BaseService


class EnrollmentService(BaseService[Enrollment]):
    entity_name = "Enrollment"
    repo: EnrollmentRepository

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, EnrollmentRepository(session))
