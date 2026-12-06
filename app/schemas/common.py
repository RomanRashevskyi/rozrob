from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

T = TypeVar("T")


class StrictSchema(BaseModel):
    """Базова схема вхідних даних: невідомі поля -> 422 (захист від Mass Assignment)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PatchSchema(StrictSchema):
    """Схема часткового оновлення: поля, що передані, не можуть бути null."""

    @model_validator(mode="after")
    def _reject_explicit_nulls(self) -> "PatchSchema":
        for name in self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"Field '{name}' cannot be null")
        return self


class ORMSchema(BaseModel):
    """Базова схема відповіді, що читає дані з ORM-об'єктів."""

    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    """Сторінка результатів із метаданими пагінації."""

    items: list[T]
    total: int = Field(description="Загальна кількість записів за поточними фільтрами")
    limit: int = Field(description="Розмір сторінки")
    offset: int = Field(description="Зміщення від початку вибірки")

    @computed_field(description="Чи є ще записи після цієї сторінки")
    @property
    def has_more(self) -> bool:
        return self.offset + len(self.items) < self.total
