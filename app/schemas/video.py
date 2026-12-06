from pydantic import ConfigDict, Field, field_validator

from app.integrations.providers import PROVIDERS, detect_provider
from app.schemas.common import ORMSchema, StrictSchema


class VideoMetadata(ORMSchema):
    """Нормалізовані метадані відео з oEmbed (без поля html — воно потенційно небезпечне)."""

    provider: str = Field(description="youtube | vimeo", examples=["youtube"])
    title: str | None = None
    author_name: str | None = None
    author_url: str | None = None
    provider_name: str | None = None
    thumbnail_url: str | None = None
    width: int | None = None
    height: int | None = None
    duration: float | None = Field(default=None, description="Тривалість, секунди (Vimeo)")


class ExternalVideoRequest(StrictSchema):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}]}
    )

    url: str = Field(
        min_length=1,
        max_length=2048,
        description="Посилання на відео YouTube або Vimeo",
    )

    @field_validator("url")
    @classmethod
    def _supported_provider_only(cls, value: str) -> str:
        if detect_provider(value) is None:
            supported = ", ".join(provider.name for provider in PROVIDERS)
            raise ValueError(f"Unsupported video URL. Supported providers: {supported}")
        return value
