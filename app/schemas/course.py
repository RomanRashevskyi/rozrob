from datetime import datetime

from pydantic import Field

from app.schemas.common import ORMSchema, PatchSchema, StrictSchema
from app.schemas.lesson import LessonShort
from app.schemas.user import UserShort


class CourseCreate(StrictSchema):
    title: str = Field(min_length=1, max_length=255, examples=["Python для початківців"])
    description: str = Field(default="", max_length=10_000)
    teacher_id: int = Field(
        gt=0,
        description="ID викладача (роль teacher/admin). З Етапу 6 береться з токена.",
    )
    is_published: bool = False


class CourseUpdate(PatchSchema):
    """teacher_id змінити не можна — тому поля тут немає."""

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
