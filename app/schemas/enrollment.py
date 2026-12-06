from datetime import datetime

from pydantic import Field

from app.schemas.common import ORMSchema, StrictSchema
from app.schemas.course import CourseShort
from app.schemas.user import UserShort


class EnrollmentCreate(StrictSchema):
    student_id: int = Field(gt=0, description="ID студента (роль student)")
    course_id: int = Field(gt=0, description="ID опублікованого курсу")


class EnrollmentRead(ORMSchema):
    id: int
    enrolled_at: datetime
    student: UserShort
    course: CourseShort
