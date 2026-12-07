from typing import Annotated

from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import UnauthorizedError
from app.db.session import get_session, get_session_factory
from app.integrations.video_metadata import VideoMetadataClient, get_video_metadata_client
from app.models.user import User
from app.services import AuthService, CourseService, EnrollmentService, LessonService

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


def get_auth_service(session: SessionDep) -> AuthService:
    return AuthService(session)


CourseServiceDep = Annotated[CourseService, Depends(get_course_service)]
LessonServiceDep = Annotated[LessonService, Depends(get_lesson_service)]
EnrollmentServiceDep = Annotated[EnrollmentService, Depends(get_enrollment_service)]
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]

# auto_error=False: помилку 401 формуємо самі (RFC 7807), а не стандартним {"detail": ...}.
# Схема потрапляє в OpenAPI, тому в Swagger UI з'являється кнопка «Authorize».
bearer_scheme = HTTPBearer(
    auto_error=False,
    description="JWT access-токен із `POST /auth/login` (без префікса `Bearer`).",
)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    auth_service: AuthServiceDep,
) -> User:
    """Залежність для захищених ендпоінтів: повертає поточного користувача або кидає 401."""
    if credentials is None:
        raise UnauthorizedError("Not authenticated")
    return await auth_service.authenticate(credentials.credentials)


CurrentUserDep = Annotated[User, Depends(get_current_user)]
