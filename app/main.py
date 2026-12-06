from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.routing import APIRoute

from app.core.config import settings
from app.core.problem import register_exception_handlers
from app.db.session import engine
from app.routers import courses, enrollments, health, lessons

DESCRIPTION = """
Навчальна платформа онлайн-навчання (монолітний застосунок, семестр 7).

**Курси** містять **уроки**; студенти **записуються** на опубліковані курси.
До уроку можна прикріпити матеріал — PDF або MP4.

### Конвенції API
* **Помилки** повертаються у форматі [RFC 7807](https://www.rfc-editor.org/rfc/rfc7807)
  з `Content-Type: application/problem+json`.
* **Списки** підтримують `limit` / `offset`, фільтрацію та сортування й повертають
  `items`, `total`, `limit`, `offset`, `has_more`.
* `PATCH` змінює лише передані поля; невідомі поля у тілі запиту дають `422`.
"""

TAGS_METADATA = [
    {"name": "Health", "description": "Перевірка стану сервісу та доступності БД."},
    {"name": "Courses", "description": "Курси: CRUD, пошук, фільтрація, сортування."},
    {
        "name": "Lessons",
        "description": "Уроки курсу та їхні матеріали (PDF/MP4): завантаження й віддача файлів.",
    },
    {"name": "Enrollments", "description": "Записи студентів на курси."},
]


def unique_operation_id(route: APIRoute) -> str:
    """Стабільні operationId (`create_course`, `upload_lesson_material`) для клієнтських SDK."""
    return route.name


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await engine.dispose()  # коректно закриваємо пул з'єднань


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        summary="REST API платформи онлайн-навчання",
        description=DESCRIPTION,
        openapi_tags=TAGS_METADATA,
        contact={"name": "Online Learning Platform (навчальний проєкт)"},
        license_info={"name": "MIT", "identifier": "MIT"},
        generate_unique_id_function=unique_operation_id,
        debug=settings.debug,
        lifespan=lifespan,
    )
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(courses.router)
    app.include_router(lessons.router)
    app.include_router(enrollments.router)
    return app


app = create_app()
