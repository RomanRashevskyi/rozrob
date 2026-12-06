from pydantic import BaseModel, Field


class ProblemDetails(BaseModel):
    """RFC 7807: єдиний формат помилок API (Content-Type: application/problem+json)."""

    type: str = Field(
        default="about:blank",
        description="URI-ідентифікатор типу проблеми",
        examples=["urn:olp:problem:not-found"],
    )
    title: str = Field(description="Короткий опис типу проблеми", examples=["Resource Not Found"])
    status: int = Field(description="HTTP-статус", examples=[404])
    detail: str = Field(
        description="Опис конкретного випадку", examples=["Course with id=42 not found"]
    )
    instance: str = Field(description="Шлях запиту", examples=["/courses/42"])


class ValidationErrorItem(BaseModel):
    field: str = Field(examples=["body.title"])
    message: str = Field(examples=["String should have at least 1 character"])
    code: str = Field(examples=["string_too_short"])


class ValidationProblemDetails(ProblemDetails):
    errors: list[ValidationErrorItem]
