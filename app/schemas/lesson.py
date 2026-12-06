from datetime import datetime
from typing import Any

from pydantic import Field

from app.schemas.common import ORMSchema, PatchSchema, StrictSchema


class LessonCreate(StrictSchema):
    title: str = Field(min_length=1, max_length=255, examples=["Змінні та типи даних"])
    content: str = Field(default="", max_length=100_000)
    order_index: int | None = Field(
        default=None,
        ge=0,
        description="Позиція в курсі. Якщо не вказано — додається в кінець.",
    )


class LessonUpdate(PatchSchema):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    content: str | None = Field(default=None, max_length=100_000)
    order_index: int | None = Field(default=None, ge=0)


class LessonShort(ORMSchema):
    id: int
    title: str
    order_index: int


class LessonRead(LessonShort):
    course_id: int
    content: str
    material_url: str | None
    external_video_metadata: dict[str, Any] | None
    created_at: datetime
