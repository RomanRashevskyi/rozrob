from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

from app.schemas.common import StrictSchema

FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class RegisterRequest(StrictSchema):
    """Роль не приймається від клієнта: нові акаунти завжди `student` (Mass Assignment)."""

    # паролі НЕ обрізаємо: пробіли можуть бути частиною пароля
    model_config = ConfigDict(
        str_strip_whitespace=False,
        json_schema_extra={
            "examples": [
                {
                    "email": "student@example.com",
                    "password": "Passw0rd!2024",
                    "full_name": "Іван Студент",
                }
            ]
        },
    )

    email: EmailStr
    password: str = Field(
        min_length=8,
        max_length=128,
        description="8–128 символів, принаймні одна літера та одна цифра",
    )
    full_name: FullName

    @field_validator("password")
    @classmethod
    def _password_strength(cls, value: str) -> str:
        if not any(char.isalpha() for char in value) or not any(char.isdigit() for char in value):
            raise ValueError("Password must contain at least one letter and one digit")
        return value


class LoginRequest(StrictSchema):
    model_config = ConfigDict(
        str_strip_whitespace=False,
        json_schema_extra={
            "examples": [{"email": "student@example.com", "password": "Passw0rd!2024"}]
        },
    )

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(StrictSchema):
    """Тіло для /auth/refresh та /auth/logout."""

    model_config = ConfigDict(str_strip_whitespace=True)

    refresh_token: str = Field(min_length=1, max_length=4096)


class TokenPair(BaseModel):
    access_token: str = Field(description="Короткоживучий JWT для заголовка Authorization")
    refresh_token: str = Field(description="Довгоживучий JWT, одноразовий (ротація)")
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Час життя access-токена, секунд")
