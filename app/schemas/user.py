from datetime import datetime

from app.models.enums import UserRole
from app.schemas.common import ORMSchema


class UserShort(ORMSchema):
    """Мінімальні публічні дані користувача (без email та інших PII)."""

    id: int
    full_name: str


class UserRead(ORMSchema):
    """Профіль користувача (власний). Хеш пароля ніколи не потрапляє у відповідь."""

    id: int
    email: str
    full_name: str
    role: UserRole
    created_at: datetime
