from app.schemas.common import ORMSchema


class UserShort(ORMSchema):
    """Мінімальні публічні дані користувача (без email та інших PII)."""

    id: int
    full_name: str
