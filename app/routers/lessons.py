from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Path, Query, Response, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import (
    CurrentUserDep,
    LessonServiceDep,
    PaginationDep,
    SessionFactoryDep,
    TeacherOrAdminDep,
    VideoClientDep,
)
from app.api.responses import (
    CONFLICT,
    FORBIDDEN,
    NOT_FOUND,
    PAYLOAD_TOO_LARGE,
    UNAUTHORIZED,
    UNPROCESSABLE,
    UNSUPPORTED_MEDIA,
)
from app.schemas.common import Page
from app.schemas.lesson import LessonCreate, LessonRead, LessonUpdate
from app.schemas.query import LessonSortField, SortOrder
from app.schemas.video import ExternalVideoRequest
from app.tasks.notifications import notify_new_material
from app.tasks.video import fetch_and_store_video_metadata

router = APIRouter(tags=["Lessons"])

CourseIdPath = Annotated[int, Path(gt=0, description="ID курсу")]
LessonIdPath = Annotated[int, Path(gt=0, description="ID уроку")]

WRITE_ERRORS = {**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND}


@router.post(
    "/courses/{course_id}/lessons",
    response_model=LessonRead,
    status_code=status.HTTP_201_CREATED,
    summary="Додати урок до курсу",
    responses={**WRITE_ERRORS, **CONFLICT, **UNPROCESSABLE},
)
async def create_lesson(
    course_id: CourseIdPath,
    data: LessonCreate,
    user: TeacherOrAdminDep,
    service: LessonServiceDep,
):
    """Лише власник курсу або `admin`. Якщо `order_index` не вказано — урок додається
    в кінець курсу. Пара (курс, order_index) унікальна: дублікат дає 409."""
    return await service.create(user, course_id, data)


@router.get(
    "/courses/{course_id}/lessons",
    response_model=Page[LessonRead],
    summary="Список уроків курсу",
    responses={**UNAUTHORIZED, **NOT_FOUND, **UNPROCESSABLE},
)
async def list_lessons(
    course_id: CourseIdPath,
    user: CurrentUserDep,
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
    """За замовчуванням уроки впорядковані за `order_index`. Уроки чужої чернетки — 404."""
    rows, total = await service.list_for_course(
        user,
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
    responses={**UNAUTHORIZED, **NOT_FOUND},
)
async def get_lesson(lesson_id: LessonIdPath, user: CurrentUserDep, service: LessonServiceDep):
    return await service.get_viewable(user, lesson_id)


@router.patch(
    "/lessons/{lesson_id}",
    response_model=LessonRead,
    summary="Оновити урок (частково)",
    responses={**WRITE_ERRORS, **CONFLICT, **UNPROCESSABLE},
)
async def update_lesson(
    lesson_id: LessonIdPath,
    data: LessonUpdate,
    user: TeacherOrAdminDep,
    service: LessonServiceDep,
):
    """Лише власник курсу або `admin`. Файли матеріалів завантажуються окремим ендпоінтом."""
    return await service.update(user, lesson_id, data)


@router.delete(
    "/lessons/{lesson_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Видалити урок",
    responses=WRITE_ERRORS,
)
async def delete_lesson(
    lesson_id: LessonIdPath, user: TeacherOrAdminDep, service: LessonServiceDep
) -> Response:
    """Лише власник курсу або `admin`. Разом з уроком видаляється й завантажений файл."""
    await service.delete(user, lesson_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- матеріали уроку ---


@router.post(
    "/lessons/{lesson_id}/material",
    response_model=LessonRead,
    summary="Завантажити матеріал уроку (PDF або MP4)",
    responses={**WRITE_ERRORS, **PAYLOAD_TOO_LARGE, **UNSUPPORTED_MEDIA, **UNPROCESSABLE},
)
async def upload_lesson_material(
    lesson_id: LessonIdPath,
    user: TeacherOrAdminDep,
    service: LessonServiceDep,
    background_tasks: BackgroundTasks,
    session_factory: SessionFactoryDep,
    file: Annotated[UploadFile, File(description="Файл `application/pdf` або `video/mp4`")],
):
    """Лише власник курсу або `admin`. Приймає `multipart/form-data` з полем `file`.

    Перевіряється: **тип** (`application/pdf`, `video/mp4`), **сигнатура файлу**
    (вміст має відповідати заявленому типу) та **розмір** (`MAX_UPLOAD_SIZE_MB`,
    за замовчуванням 50 МБ). Ім'я файлу на диску генерується сервером.
    Новий файл замінює попередній.

    Після відповіді у фоні (`BackgroundTasks`) студентам курсу надсилається
    сповіщення про новий матеріал (поки що симуляція — запис у лог).
    """
    lesson = await service.upload_material(user, lesson_id, file)
    background_tasks.add_task(
        notify_new_material, lesson_id=lesson_id, session_factory=session_factory
    )
    return lesson


@router.get(
    "/lessons/{lesson_id}/material",
    response_class=FileResponse,
    summary="Отримати матеріал уроку",
    responses={
        200: {
            "description": "Файл матеріалу (підтримуються Range-запити для відео)",
            "content": {"application/pdf": {}, "video/mp4": {}},
        },
        **UNAUTHORIZED,
        **NOT_FOUND,
    },
)
async def download_lesson_material(
    lesson_id: LessonIdPath, user: CurrentUserDep, service: LessonServiceDep
):
    """Потрібен access-токен. Віддає файл із коректним `Content-Type` і `nosniff`.
    Шлях береться лише з БД, не від клієнта."""
    path, media_type = await service.get_material(user, lesson_id)
    return FileResponse(
        path,
        media_type=media_type,
        filename=f"lesson-{lesson_id}{path.suffix}",
        content_disposition_type="inline",
    )


@router.delete(
    "/lessons/{lesson_id}/material",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Видалити матеріал уроку",
    responses=WRITE_ERRORS,
)
async def delete_lesson_material(
    lesson_id: LessonIdPath, user: TeacherOrAdminDep, service: LessonServiceDep
) -> Response:
    await service.delete_material(user, lesson_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- зовнішнє відео (YouTube / Vimeo) ---


@router.put(
    "/lessons/{lesson_id}/external-video",
    response_model=LessonRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Прикріпити зовнішнє відео (метадані — у фоні)",
    responses={**WRITE_ERRORS, **UNPROCESSABLE},
)
async def attach_external_video(
    lesson_id: LessonIdPath,
    data: ExternalVideoRequest,
    background_tasks: BackgroundTasks,
    user: TeacherOrAdminDep,
    service: LessonServiceDep,
    session_factory: SessionFactoryDep,
    video_client: VideoClientDep,
):
    """Лише власник курсу або `admin`. Одразу повертає **202 Accepted** зі статусом
    `pending` у `external_video_metadata`. Метадані (назва, автор, мініатюра) підтягуються
    у фоні через oEmbed; результат з'явиться в уроці зі статусом `ready` або `failed`."""
    lesson = await service.attach_external_video(user, lesson_id, data.url)
    background_tasks.add_task(
        fetch_and_store_video_metadata,
        lesson_id=lesson_id,
        url=data.url,
        session_factory=session_factory,
        client=video_client,
    )
    return lesson


@router.delete(
    "/lessons/{lesson_id}/external-video",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Відкріпити зовнішнє відео",
    responses=WRITE_ERRORS,
)
async def detach_external_video(
    lesson_id: LessonIdPath, user: TeacherOrAdminDep, service: LessonServiceDep
) -> Response:
    await service.clear_external_video(user, lesson_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
