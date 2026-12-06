from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.api.deps import SessionDep
from app.core.config import settings
from app.schemas.health import HealthResponse

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Перевірка стану сервісу",
    responses={503: {"description": "База даних недоступна"}},
)
async def health(session: SessionDep, response: Response) -> HealthResponse:
    """Повертає 200, якщо застосунок та БД працюють, інакше 503."""
    try:
        await session.execute(text("SELECT 1"))
        db_state, overall = "up", "ok"
    except Exception:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        db_state, overall = "down", "degraded"

    return HealthResponse(
        status=overall,
        database=db_state,
        environment=settings.environment,
        version=settings.app_version,
    )
