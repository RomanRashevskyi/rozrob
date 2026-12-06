from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"] = Field(description="Загальний стан сервісу")
    database: Literal["up", "down"] = Field(description="Доступність PostgreSQL")
    environment: str = Field(description="Поточне середовище (dev/test/prod)")
    version: str = Field(description="Версія застосунку")
