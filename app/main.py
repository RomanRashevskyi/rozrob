from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.routing import APIRoute

from app.core.config import settings
from app.core.logging import setup_logging
from app.core.middleware import BodySizeLimitMiddleware, SecurityHeadersMiddleware
from app.core.problem import register_exception_handlers
from app.db.session import engine
from app.integrations.github_oauth import close_github_client
from app.integrations.video_metadata import close_video_metadata_client
from app.routers import auth, courses, enrollments, external, health, lessons, oauth, users

DESCRIPTION = """
Навчальна платформа онлайн-навчання (монолітний застосунок, семестр 7).

**Курси** містять **уроки**; студенти **записуються** на опубліковані курси.
До уроку можна прикріпити матеріал — PDF або MP4 — чи посилання на відео YouTube/Vimeo.

### Автентифікація
1. `POST /auth/register` — реєстрація, `POST /auth/login` — пара токенів `access` + `refresh`.
2. Натисніть **Authorize** і вставте `access_token`.
3. `POST /auth/refresh` — ротація пари, `POST /auth/logout` — відкликання сесії.
4. **GitHub (OAuth2)**: відкрийте в браузері `GET /auth/oauth/github/login`; прив'язка до
   наявного акаунта — `POST /auth/oauth/github/link`.
5. Ендпоінти автентифікації мають ліміт частоти (`429` + `Retry-After`).

### Ролі та доступ
| Роль | Можливості |
|------|-----------|
| `student` | переглядає опубліковані курси, записується на них (для себе) |
| `teacher` | створює курси; редагує **лише свої** курси, уроки, матеріали |
| `admin` | керує будь-якими курсами, змінює ролі користувачів |

* `401` — немає або недійсний токен; `403` — токен дійсний, але прав недостатньо;
  `404` — ресурс не існує **або прихований** (чужа чернетка курсу).

### Конвенції API
* **Помилки** повертаються у форматі [RFC 7807](https://www.rfc-editor.org/rfc/rfc7807)
  з `Content-Type: application/problem+json`.
* **Списки** підтримують `limit` / `offset`, фільтрацію та сортування й повертають
  `items`, `total`, `limit`, `offset`, `has_more`.
* `PATCH` змінює лише передані поля; невідомі поля у тілі запиту дають `422`.
* Розмір тіла запиту обмежений (`413`); завантаження файлів мають окремий ліміт.
* Довгі операції (метадані зовнішнього відео, сповіщення) виконуються у фоні.
"""

TAGS_METADATA = [
    {"name": "Health", "description": "Перевірка стану сервісу та доступності БД."},
    {
        "name": "Auth",
        "description": (
            "Реєстрація, вхід, оновлення та відкликання JWT-токенів (Argon2id); "
            "вхід через GitHub (OAuth2)."
        ),
    },
    {"name": "Users", "description": "Керування ролями користувачів (лише admin)."},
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

CORS_ALLOWED_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
CORS_ALLOWED_HEADERS = ["Authorization", "Content-Type", "Accept"]
CORS_EXPOSED_HEADERS = ["X-Cache", "Content-Disposition", "WWW-Authenticate", "Retry-After"]


def unique_operation_id(route: APIRoute) -> str:
    """Стабільні operationId (`create_course`, `upload_lesson_material`) для клієнтських SDK."""
    return route.name


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await close_video_metadata_client()  # закриваємо пули HTTP-з'єднань
    await close_github_client()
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
        debug=settings.debug,  # у prod завжди False (перевіряє ProdSettings)
        # у production документація вимкнена (DOCS_ENABLED=false)
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
        lifespan=lifespan,
    )
    register_exception_handlers(app)

    # Порядок: middleware, додане ОСТАННІМ, виконується першим (найзовнішнє).
    #   SecurityHeaders -> CORS -> TrustedHost -> BodySizeLimit -> застосунок
    app.add_middleware(BodySizeLimitMiddleware)

    hosts = settings.allowed_hosts_list
    if hosts and "*" not in hosts:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)

    origins = settings.cors_origins
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,  # лише білий список, без "*"
            allow_credentials=False,  # токени йдуть у заголовку Authorization, не в cookie
            allow_methods=CORS_ALLOWED_METHODS,
            allow_headers=CORS_ALLOWED_HEADERS,
            expose_headers=CORS_EXPOSED_HEADERS,
            max_age=settings.cors_max_age_seconds,
        )
    if settings.security_headers_enabled:
        app.add_middleware(SecurityHeadersMiddleware, hsts=settings.hsts_enabled)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(oauth.router)
    app.include_router(users.router)
    app.include_router(courses.router)
    app.include_router(lessons.router)
    app.include_router(enrollments.router)
    app.include_router(external.router)
    return app


app = create_app()
