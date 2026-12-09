from pydantic import BaseModel, Field


class AuthorizationStart(BaseModel):
    authorization_url: str = Field(
        description="URL сторінки авторизації GitHub; відкрийте його в тому ж браузері"
    )
