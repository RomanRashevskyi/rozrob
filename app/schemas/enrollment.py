from datetime import datetime

from pydantic import ConfigDict, Field

from app.schemas.common import ORMSchema, StrictSchema
from app.schemas.course import CourseShort
from app.schemas.user import UserShort


class EnrollmentCreate(StrictSchema):
    """Студент завжди записується сам: student_id береться з токена, а не з тіла запиту."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"course_id": 1}]})

    course_id: int = Field(gt=0, description="ID опублікованого курсу")


class EnrollmentRead(ORMSchema):
    id: int
    enrolled_at: datetime
    student: UserShort
    course: CourseShort
