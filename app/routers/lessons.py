from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status

from app.api.deps import LessonServiceDep, PaginationDep
from app.api.responses import CONFLICT, NOT_FOUND, UNPROCESSABLE
from app.schemas.common import Page
from app.schemas.lesson import LessonCreate, LessonRead, LessonUpdate
from app.schemas.query import LessonSortField, SortOrder

router = APIRouter(tags=["Lessons"])

CourseIdPath = Annotated[int, Path(gt=0, description="ID курсу")]
LessonIdPath = Annotated[int, Path(gt=0, description="ID уроку")]


@router.post(
    "/courses/{course_id}/lessons",
    response_model=LessonRead,
    status_code=status.HTTP_201_CREATED,
    summary="Додати урок до курсу",
    responses={**NOT_FOUND, **CONFLICT, **UNPROCESSABLE},
)
async def create_lesson(course_id: CourseIdPath, data: LessonCreate, service: LessonServiceDep):
    """Якщо `order_index` не вказано — урок додається в кінець курсу.
    Пара (курс, order_index) унікальна: дублікат дає 409."""
    return await service.create(course_id, data)


@router.get(
    "/courses/{course_id}/lessons",
    response_model=Page[LessonRead],
    summary="Список уроків курсу",
    responses={**NOT_FOUND, **UNPROCESSABLE},
)
async def list_lessons(
    course_id: CourseIdPath,
    service: LessonServiceDep,
    pagination: PaginationDep,
    search: Annotated[
        str | None, Query(min_length=1, max_length=100, description="Пошук за назвою")
    ] = None,
    sort_by: Annotated[LessonSortField, Query(description="Поле сортування")] = (
        LessonSortField.ORDER_INDEX
    ),
    order: Annotated[SortOrder, Query(description="Напрямок сортування")] = SortOrder.ASC,
):
    rows, total = await service.list_for_course(
        course_id,
        search=search,
        sort_by=sort_by.value,
        descending=order is SortOrder.DESC,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page[LessonRead](
        items=[LessonRead.model_validate(row) for row in rows],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/lessons/{lesson_id}",
    response_model=LessonRead,
    summary="Деталі уроку",
    responses=NOT_FOUND,
)
async def get_lesson(lesson_id: LessonIdPath, service: LessonServiceDep):
    return await service.get_or_404(lesson_id)


@router.patch(
    "/lessons/{lesson_id}",
    response_model=LessonRead,
    summary="Оновити урок (частково)",
    responses={**NOT_FOUND, **CONFLICT, **UNPROCESSABLE},
)
async def update_lesson(lesson_id: LessonIdPath, data: LessonUpdate, service: LessonServiceDep):
    """Оновлює лише передані поля. Файли матеріалів додаються окремим ендпоінтом (Етап 3)."""
    return await service.update(lesson_id, data)


@router.delete(
    "/lessons/{lesson_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Видалити урок",
    responses=NOT_FOUND,
)
async def delete_lesson(lesson_id: LessonIdPath, service: LessonServiceDep) -> Response:
    await service.delete(lesson_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
