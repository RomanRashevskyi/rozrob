from typing import Annotated

from fastapi import Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.session import get_session, get_session_factory
from app.integrations.video_metadata import VideoMetadataClient, get_video_metadata_client
from app.services import CourseService, EnrollmentService, LessonService

SessionDep = Annotated[AsyncSession, Depends(get_session)]
SessionFactoryDep = Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)]
VideoClientDep = Annotated[VideoMetadataClient, Depends(get_video_metadata_client)]


class PaginationParams:
    """Спільні query-параметри limit/offset для всіх списків."""

    def __init__(
        self,
        limit: Annotated[int, Query(ge=1, le=100, description="Розмір сторінки (1–100)")] = 20,
        offset: Annotated[int, Query(ge=0, description="Скільки записів пропустити")] = 0,
    ) -> None:
        self.limit = limit
        self.offset = offset


PaginationDep = Annotated[PaginationParams, Depends()]


def get_course_service(session: SessionDep) -> CourseService:
    return CourseService(session)


def get_lesson_service(session: SessionDep) -> LessonService:
    return LessonService(session)


def get_enrollment_service(session: SessionDep) -> EnrollmentService:
    return EnrollmentService(session)


CourseServiceDep = Annotated[CourseService, Depends(get_course_service)]
LessonServiceDep = Annotated[LessonService, Depends(get_lesson_service)]
EnrollmentServiceDep = Annotated[EnrollmentService, Depends(get_enrollment_service)]
