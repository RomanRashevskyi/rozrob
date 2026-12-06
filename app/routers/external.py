from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import VideoClientDep
from app.api.responses import BAD_GATEWAY, GATEWAY_TIMEOUT, NOT_FOUND, UNPROCESSABLE
from app.schemas.video import VideoMetadata

router = APIRouter(prefix="/external", tags=["External"])


@router.get(
    "/video-metadata",
    response_model=VideoMetadata,
    response_model_exclude_none=True,
    summary="Метадані відео YouTube / Vimeo (oEmbed)",
    responses={
        200: {
            "description": "Метадані відео",
            "headers": {
                "X-Cache": {
                    "description": "HIT — відповідь із кешу, MISS — отримана від провайдера",
                    "schema": {"type": "string", "enum": ["HIT", "MISS"]},
                }
            },
        },
        **NOT_FOUND,
        **UNPROCESSABLE,
        **BAD_GATEWAY,
        **GATEWAY_TIMEOUT,
    },
)
async def get_video_metadata(
    url: Annotated[
        str,
        Query(
            min_length=1,
            max_length=2048,
            description="Посилання на відео YouTube або Vimeo",
            examples=["https://www.youtube.com/watch?v=dQw4w9WgXcQ"],
        ),
    ],
    response: Response,
    client: VideoClientDep,
):
    """Звертається до oEmbed-ендпоінта провайдера через `httpx` з тайм-аутом і повторами
    при тимчасових збоях. Успішні відповіді кешуються в пам'яті (TTL), заголовок `X-Cache`
    показує, звідки взято дані. Помилки: 404 (відео немає), 502 (збій провайдера),
    504 (тайм-аут), 422 (непідтримуване посилання)."""
    result = await client.fetch(url)
    response.headers["X-Cache"] = "HIT" if result.cached else "MISS"
    return result.metadata
