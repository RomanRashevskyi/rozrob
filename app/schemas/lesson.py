from datetime import datetime
from typing import Any

from pydantic import ConfigDict, Field

from app.schemas.common import ORMSchema, PatchSchema, StrictSchema


class LessonCreate(StrictSchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "title": "Змінні та типи даних",
                    "content": "У цьому уроці розглянемо int, str, bool та list.",
                    "order_index": 0,
                }
            ]
        }
    )

    title: str = Field(min_length=1, max_length=255, examples=["Змінні та типи даних"])
    content: str = Field(default="", max_length=100_000, description="Текст уроку")
    order_index: int | None = Field(
        default=None,
        ge=0,
        description="Позиція в курсі. Якщо не вказано — додається в кінець.",
    )


class LessonUpdate(PatchSchema):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"title": "Нова назва уроку"}, {"order_index": 3}]}
    )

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
    material_url: str | None = Field(
        description=(
            "Відносний шлях до завантаженого файлу (PDF/MP4) або null. "
            "Сам файл віддає GET /lessons/{id}/material."
        ),
        examples=["lessons/1/3f2a9c0d5e7b4c1a8f6e2d4b9a0c7e11.pdf"],
    )
    external_video_metadata: dict[str, Any] | None = Field(
        description="Метадані зовнішнього відео (заповнюється з Етапу 4)"
    )
    created_at: datetime
