from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import settings
from app.core.problem import register_exception_handlers
from app.db.session import engine
from app.routers import courses, enrollments, health, lessons


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await engine.dispose()  # коректно закриваємо пул з'єднань


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        description=(
            "Навчальна платформа онлайн-навчання (монолітний застосунок).\n\n"
            "Усі помилки повертаються у форматі **RFC 7807** "
            "(`Content-Type: application/problem+json`)."
        ),
        lifespan=lifespan,
    )
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(courses.router)
    app.include_router(lessons.router)
    app.include_router(enrollments.router)
    return app


app = create_app()
