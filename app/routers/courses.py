from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status

from app.api.deps import CourseServiceDep, CurrentUserDep, PaginationDep, TeacherOrAdminDep
from app.api.responses import FORBIDDEN, NOT_FOUND, UNAUTHORIZED, UNPROCESSABLE
from app.schemas.common import Page
from app.schemas.course import CourseCreate, CourseDetail, CourseRead, CourseUpdate
from app.schemas.query import CourseSortField, SortOrder

router = APIRouter(prefix="/courses", tags=["Courses"])

CourseIdPath = Annotated[int, Path(gt=0, description="ID курсу")]


@router.post(
    "",
    response_model=CourseDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Створити курс",
    responses={**UNAUTHORIZED, **FORBIDDEN, **UNPROCESSABLE},
)
async def create_course(data: CourseCreate, user: TeacherOrAdminDep, service: CourseServiceDep):
    """Доступно ролям `teacher` та `admin`. Автором курсу стає поточний користувач
    (поле `teacher_id` у тілі не приймається)."""
    return await service.create(user, data)


@router.get(
    "",
    response_model=Page[CourseRead],
    summary="Список курсів",
    responses={**UNAUTHORIZED, **UNPROCESSABLE},
)
async def list_courses(
    user: CurrentUserDep,
    service: CourseServiceDep,
    pagination: PaginationDep,
    search: Annotated[
        str | None,
        Query(min_length=1, max_length=100, description="Пошук за назвою або описом"),
    ] = None,
    teacher_id: Annotated[int | None, Query(gt=0, description="Фільтр за викладачем")] = None,
    is_published: Annotated[bool | None, Query(description="Фільтр за публікацією")] = None,
    sort_by: Annotated[CourseSortField, Query(description="Поле сортування")] = (
        CourseSortField.CREATED_AT
    ),
    order: Annotated[SortOrder, Query(description="Напрямок сортування")] = SortOrder.DESC,
):
    """Видимість залежить від ролі: студент бачить лише опубліковані курси, викладач —
    опубліковані та власні чернетки, адміністратор — усі."""
    rows, total = await service.search(
        user,
        search=search,
        teacher_id=teacher_id,
        is_published=is_published,
        sort_by=sort_by.value,
        descending=order is SortOrder.DESC,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page[CourseRead](
        items=[CourseRead.model_validate(row) for row in rows],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/{course_id}",
    response_model=CourseDetail,
    summary="Деталі курсу",
    responses={**UNAUTHORIZED, **NOT_FOUND},
)
async def get_course(course_id: CourseIdPath, user: CurrentUserDep, service: CourseServiceDep):
    """Курс із викладачем та впорядкованим списком уроків (2 запити до БД).
    Чужа неопублікована чернетка повертає 404."""
    return await service.get_detail(user, course_id)


@router.patch(
    "/{course_id}",
    response_model=CourseDetail,
    summary="Оновити курс (частково)",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **UNPROCESSABLE},
)
async def update_course(
    course_id: CourseIdPath,
    data: CourseUpdate,
    user: TeacherOrAdminDep,
    service: CourseServiceDep,
):
    """Лише власник курсу або `admin`. Оновлює лише передані поля."""
    return await service.update(user, course_id, data)


@router.delete(
    "/{course_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Видалити курс",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
)
async def delete_course(
    course_id: CourseIdPath, user: TeacherOrAdminDep, service: CourseServiceDep
) -> Response:
    """Лише власник курсу або `admin`. Каскадно видаляє уроки, записи та файли."""
    await service.delete(user, course_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
