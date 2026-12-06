from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status

from app.api.deps import EnrollmentServiceDep, PaginationDep
from app.api.responses import CONFLICT, NOT_FOUND, UNPROCESSABLE
from app.schemas.common import Page
from app.schemas.enrollment import EnrollmentCreate, EnrollmentRead
from app.schemas.query import EnrollmentSortField, SortOrder

router = APIRouter(prefix="/enrollments", tags=["Enrollments"])

EnrollmentIdPath = Annotated[int, Path(gt=0, description="ID запису на курс")]


@router.post(
    "",
    response_model=EnrollmentRead,
    status_code=status.HTTP_201_CREATED,
    summary="Записати студента на курс",
    responses={**NOT_FOUND, **CONFLICT, **UNPROCESSABLE},
)
async def create_enrollment(data: EnrollmentCreate, service: EnrollmentServiceDep):
    """Студент має мати роль `student`, курс — бути опублікованим.
    Повторний запис того ж студента на той самий курс дає 409."""
    return await service.create(data)


@router.get(
    "",
    response_model=Page[EnrollmentRead],
    summary="Список записів на курси",
    responses=UNPROCESSABLE,
)
async def list_enrollments(
    service: EnrollmentServiceDep,
    pagination: PaginationDep,
    student_id: Annotated[int | None, Query(gt=0, description="Фільтр за студентом")] = None,
    course_id: Annotated[int | None, Query(gt=0, description="Фільтр за курсом")] = None,
    sort_by: Annotated[EnrollmentSortField, Query(description="Поле сортування")] = (
        EnrollmentSortField.ENROLLED_AT
    ),
    order: Annotated[SortOrder, Query(description="Напрямок сортування")] = SortOrder.DESC,
):
    """Студент і курс підвантажуються JOIN-ами в тому ж запиті (без N+1)."""
    rows, total = await service.search(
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
    responses=NOT_FOUND,
)
async def get_enrollment(enrollment_id: EnrollmentIdPath, service: EnrollmentServiceDep):
    return await service.get_detail(enrollment_id)


@router.delete(
    "/{enrollment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Скасувати запис на курс",
    responses=NOT_FOUND,
)
async def delete_enrollment(
    enrollment_id: EnrollmentIdPath, service: EnrollmentServiceDep
) -> Response:
    await service.delete(enrollment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
