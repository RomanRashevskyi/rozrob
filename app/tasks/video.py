"""Фонова задача: завантаження метаданих зовнішнього відео та збереження в уроці."""

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import AppError
from app.integrations.video_metadata import VideoMetadataClient
from app.models import Lesson

logger = logging.getLogger(__name__)


async def fetch_and_store_video_metadata(
    *,
    lesson_id: int,
    url: str,
    session_factory: async_sessionmaker[AsyncSession],
    client: VideoMetadataClient,
) -> None:
    """Результат (ready/failed) записується в lessons.external_video_metadata (JSONB).
    Виняток назовні не пробрасується: клієнт уже отримав відповідь 202."""
    fetched_at = datetime.now(UTC).isoformat()
    metadata: dict[str, Any]
    try:
        result = await client.fetch(url)
        metadata = {
            "url": url,
            "status": "ready",
            **result.metadata.model_dump(mode="json", exclude_none=True),
            "fetched_at": fetched_at,
        }
    except AppError as exc:
        logger.warning("Video metadata for lesson %s failed: %s", lesson_id, exc.detail)
        metadata = {"url": url, "status": "failed", "error": exc.detail, "fetched_at": fetched_at}
    except Exception:
        logger.exception("Unexpected error while fetching video metadata for lesson %s", lesson_id)
        metadata = {
            "url": url,
            "status": "failed",
            "error": "Unexpected error",
            "fetched_at": fetched_at,
        }

    try:
        async with session_factory() as session:
            lesson = await session.get(Lesson, lesson_id)
            current = (lesson.external_video_metadata or {}) if lesson else {}
            # урок видалили або користувач уже замінив посилання — застарілий результат ігноруємо
            if lesson is None or current.get("url") != url or current.get("status") != "pending":
                return
            lesson.external_video_metadata = metadata
            await session.commit()
    except Exception:
        logger.exception("Failed to store video metadata for lesson %s", lesson_id)
