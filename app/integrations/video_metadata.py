"""Клієнт oEmbed (YouTube / Vimeo) на httpx.

* тайм-аут на запит (connect окремо), без редиректів;
* retry з експоненційною паузою — лише для збоїв мережі, тайм-аутів, 429 та 5xx;
* 4xx від провайдера = відео не знайдене/приватне -> 404 без повторів;
* успішні відповіді кешуються в пам'яті (TTL).
"""

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import ValidationError

from app.core.cache import TTLCache
from app.core.config import settings
from app.core.exceptions import (
    AppError,
    BusinessRuleError,
    ExternalServiceError,
    ExternalServiceTimeoutError,
    NotFoundError,
)
from app.integrations.providers import PROVIDERS, Provider, detect_provider
from app.schemas.video import VideoMetadata

logger = logging.getLogger(__name__)

METADATA_FIELDS = (
    "title",
    "author_name",
    "author_url",
    "provider_name",
    "thumbnail_url",
    "width",
    "height",
    "duration",
)
RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})
NOT_FOUND_STATUSES = frozenset({400, 401, 403, 404})


@dataclass(frozen=True)
class VideoMetadataResult:
    metadata: VideoMetadata
    cached: bool


class VideoMetadataClient:
    def __init__(
        self,
        http_client: httpx.AsyncClient,
        cache: TTLCache[VideoMetadata],
        *,
        max_retries: int,
        backoff_seconds: float,
    ) -> None:
        self._http = http_client
        self._cache = cache
        self._max_retries = max_retries
        self._backoff_seconds = backoff_seconds

    async def aclose(self) -> None:
        await self._http.aclose()

    async def fetch(self, video_url: str) -> VideoMetadataResult:
        video_url = video_url.strip()
        provider = detect_provider(video_url)
        if provider is None:
            supported = ", ".join(p.name for p in PROVIDERS)
            raise BusinessRuleError(f"Unsupported video URL. Supported providers: {supported}")

        cached = self._cache.get(video_url)
        if cached is not None:
            return VideoMetadataResult(cached, cached=True)

        metadata = await self._request_with_retries(provider, video_url)
        self._cache.set(video_url, metadata)
        return VideoMetadataResult(metadata, cached=False)

    async def _request_with_retries(self, provider: Provider, video_url: str) -> VideoMetadata:
        last_error: AppError | None = None
        attempts = self._max_retries + 1

        for attempt in range(attempts):
            try:
                response = await self._http.get(
                    provider.oembed_endpoint, params={"url": video_url, "format": "json"}
                )
            except httpx.TimeoutException:
                last_error = ExternalServiceTimeoutError(f"{provider.name} did not respond in time")
            except httpx.TransportError:
                last_error = ExternalServiceError(f"{provider.name} is unreachable")
            else:
                if response.status_code == 200:
                    return self._parse(provider, response)
                if response.status_code in NOT_FOUND_STATUSES:
                    raise NotFoundError("Video not found or not available for embedding")
                if response.status_code in RETRYABLE_STATUSES:
                    last_error = ExternalServiceError(
                        f"{provider.name} returned HTTP {response.status_code}"
                    )
                else:
                    raise ExternalServiceError(
                        f"{provider.name} returned unexpected HTTP {response.status_code}"
                    )

            if attempt < attempts - 1:
                delay = self._backoff_seconds * (2**attempt)
                logger.warning(
                    "oEmbed request to %s failed (attempt %d/%d): %s; retrying in %.2fs",
                    provider.name,
                    attempt + 1,
                    attempts,
                    last_error.detail,
                    delay,
                )
                await asyncio.sleep(delay)

        assert last_error is not None  # цикл виконується щонайменше один раз
        logger.error("oEmbed request to %s failed after %d attempts", provider.name, attempts)
        raise last_error

    @staticmethod
    def _parse(provider: Provider, response: httpx.Response) -> VideoMetadata:
        try:
            payload: Any = response.json()
        except ValueError as exc:
            raise ExternalServiceError(f"{provider.name} returned invalid JSON") from exc
        if not isinstance(payload, dict):
            raise ExternalServiceError(f"{provider.name} returned an unexpected response")

        fields = {key: payload[key] for key in METADATA_FIELDS if payload.get(key) is not None}
        try:
            return VideoMetadata(provider=provider.name, **fields)
        except ValidationError as exc:
            raise ExternalServiceError(f"{provider.name} returned an unexpected format") from exc


_client: VideoMetadataClient | None = None


def get_video_metadata_client() -> VideoMetadataClient:
    """Один спільний клієнт на процес (пул з'єднань + спільний кеш). У тестах підміняється."""
    global _client
    if _client is None:
        timeout = httpx.Timeout(
            settings.oembed_timeout_seconds,
            connect=min(3.0, settings.oembed_timeout_seconds),
        )
        http_client = httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=False,
            headers={"User-Agent": f"OnlineLearningPlatform/{settings.app_version}"},
        )
        _client = VideoMetadataClient(
            http_client,
            TTLCache(
                ttl_seconds=settings.oembed_cache_ttl_seconds,
                max_entries=settings.oembed_cache_max_entries,
            ),
            max_retries=settings.oembed_max_retries,
            backoff_seconds=settings.oembed_retry_backoff_seconds,
        )
    return _client


async def close_video_metadata_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None
