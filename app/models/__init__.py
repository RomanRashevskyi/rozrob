"""Імпорт усіх моделей реєструє їх у Base.metadata (потрібно для Alembic)."""

from app.models.course import Course
from app.models.enrollment import Enrollment
from app.models.enums import UserRole
from app.models.lesson import Lesson
from app.models.progress import Progress
from app.models.quiz import Quiz, QuizSubmission
from app.models.refresh_token import RefreshToken
from app.models.user import User

__all__ = [
    "Course",
    "Enrollment",
    "Lesson",
    "Progress",
    "Quiz",
    "QuizSubmission",
    "RefreshToken",
    "User",
    "UserRole",
]
