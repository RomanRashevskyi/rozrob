from datetime import datetime

from pydantic import ConfigDict, Field

from app.schemas.common import ORMSchema, PatchSchema, StrictSchema
from app.schemas.lesson import LessonShort
from app.schemas.user import UserShort


class CourseCreate(StrictSchema):
    """Автор курсу береться з токена, тому teacher_id тут немає: клієнт не може створити
    курс «від імені» іншого викладача (невідоме поле -> 422)."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "title": "Python для початківців",
                    "description": "Базовий курс: синтаксис, функції, робота з файлами.",
                    "is_published": True,
                }
            ]
        }
    )

    title: str = Field(min_length=1, max_length=255, examples=["Python для початківців"])
    description: str = Field(default="", max_length=10_000)
    is_published: bool = Field(default=False, description="Чи видимий курс для студентів")


class CourseUpdate(PatchSchema):
    """teacher_id змінити не можна — тому поля тут немає."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"is_published": True}, {"title": "Нова назва"}]}
    )

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=10_000)
    is_published: bool | None = None


class CourseShort(ORMSchema):
    id: int
    title: str
    is_published: bool


class CourseRead(CourseShort):
    description: str
    created_at: datetime
    teacher: UserShort


class CourseDetail(CourseRead):
    lessons: list[LessonShort]
