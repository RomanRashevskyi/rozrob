from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status

from app.api.deps import CurrentUserDep, EnrollmentServiceDep, PaginationDep, StudentDep
from app.api.responses import CONFLICT, FORBIDDEN, NOT_FOUND, UNAUTHORIZED, UNPROCESSABLE
from app.schemas.common import Page
from app.schemas.enrollment import EnrollmentCreate, EnrollmentRead
from app.schemas.query import EnrollmentSortField, SortOrder

router = APIRouter(prefix="/enrollments", tags=["Enrollments"])

EnrollmentIdPath = Annotated[int, Path(gt=0, description="ID запису на курс")]


@router.post(
    "",
    response_model=EnrollmentRead,
    status_code=status.HTTP_201_CREATED,
    summary="Записатися на курс",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **CONFLICT, **UNPROCESSABLE},
)
async def create_enrollment(
    data: EnrollmentCreate, student: StudentDep, service: EnrollmentServiceDep
):
    """Лише роль `student`, і лише для себе (`student_id` береться з токена).
    Курс має бути опублікованим, повторний запис дає 409."""
    return await service.create(student, data)


@router.get(
    "",
    response_model=Page[EnrollmentRead],
    summary="Список записів на курси",
    responses={**UNAUTHORIZED, **FORBIDDEN, **UNPROCESSABLE},
)
async def list_enrollments(
    user: CurrentUserDep,
    service: EnrollmentServiceDep,
    pagination: PaginationDep,
    student_id: Annotated[int | None, Query(gt=0, description="Фільтр за студентом")] = None,
    course_id: Annotated[int | None, Query(gt=0, description="Фільтр за курсом")] = None,
    sort_by: Annotated[EnrollmentSortField, Query(description="Поле сортування")] = (
        EnrollmentSortField.ENROLLED_AT
    ),
    order: Annotated[SortOrder, Query(description="Напрямок сортування")] = SortOrder.DESC,
):
    """Результат залежить від ролі: студент бачить лише свої записи, викладач — записи
    на власні курси, адміністратор — усі. Студент із чужим `student_id` отримає 403."""
    rows, total = await service.search(
        user,
        student_id=student_id,
        course_id=course_id,
        sort_by=sort_by.value,
        descending=order is SortOrder.DESC,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page[EnrollmentRead](
        items=[EnrollmentRead.model_validate(row) for row in rows],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/{enrollment_id}",
    response_model=EnrollmentRead,
    summary="Деталі запису на курс",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def get_enrollment(
    enrollment_id: EnrollmentIdPath, user: CurrentUserDep, service: EnrollmentServiceDep
):
    return await service.get_detail(user, enrollment_id)


@router.delete(
    "/{enrollment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Скасувати запис на курс",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def delete_enrollment(
    enrollment_id: EnrollmentIdPath, user: CurrentUserDep, service: EnrollmentServiceDep
) -> Response:
    """Власний запис (студент), запис на власний курс (викладач) або будь-який (адмін)."""
    await service.delete(user, enrollment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
