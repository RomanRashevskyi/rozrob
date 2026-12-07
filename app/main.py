from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.routing import APIRoute

from app.core.config import settings
from app.core.logging import setup_logging
from app.core.problem import register_exception_handlers
from app.db.session import engine
from app.integrations.video_metadata import close_video_metadata_client
from app.routers import auth, courses, enrollments, external, health, lessons

DESCRIPTION = """
Навчальна платформа онлайн-навчання (монолітний застосунок, семестр 7).

**Курси** містять **уроки**; студенти **записуються** на опубліковані курси.
До уроку можна прикріпити матеріал — PDF або MP4 — чи посилання на відео YouTube/Vimeo.

### Автентифікація
1. `POST /auth/register` — реєстрація, `POST /auth/login` — пара токенів `access` + `refresh`.
2. Натисніть **Authorize** і вставте `access_token` (захищені ендпоінти: `GET /auth/me`).
3. `POST /auth/refresh` — ротація пари, `POST /auth/logout` — відкликання сесії.

### Конвенції API
* **Помилки** повертаються у форматі [RFC 7807](https://www.rfc-editor.org/rfc/rfc7807)
  з `Content-Type: application/problem+json`.
* **Списки** підтримують `limit` / `offset`, фільтрацію та сортування й повертають
  `items`, `total`, `limit`, `offset`, `has_more`.
* `PATCH` змінює лише передані поля; невідомі поля у тілі запиту дають `422`.
* Довгі операції (метадані зовнішнього відео, сповіщення) виконуються у фоні.
"""

TAGS_METADATA = [
    {"name": "Health", "description": "Перевірка стану сервісу та доступності БД."},
    {
        "name": "Auth",
        "description": "Реєстрація, вхід, оновлення та відкликання JWT-токенів (Argon2id).",
    },
    {"name": "Courses", "description": "Курси: CRUD, пошук, фільтрація, сортування."},
    {
        "name": "Lessons",
        "description": "Уроки курсу, їхні матеріали (PDF/MP4) та посилання на зовнішнє відео.",
    },
    {"name": "Enrollments", "description": "Записи студентів на курси."},
    {
        "name": "External",
        "description": "Інтеграції із зовнішніми REST API (oEmbed YouTube / Vimeo).",
    },
]


def unique_operation_id(route: APIRoute) -> str:
    """Стабільні operationId (`create_course`, `upload_lesson_material`) для клієнтських SDK."""
    return route.name


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await close_video_metadata_client()  # закриваємо пул HTTP-з'єднань
    await engine.dispose()  # коректно закриваємо пул з'єднань БД


def create_app() -> FastAPI:
    setup_logging(settings.log_level)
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
        # у production документація вимкнена (DOCS_ENABLED=false)
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
        lifespan=lifespan,
    )
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(courses.router)
    app.include_router(lessons.router)
    app.include_router(enrollments.router)
    app.include_router(external.router)
    return app


app = create_app()
