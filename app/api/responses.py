"""Готові описи помилкових відповідей для OpenAPI (формат RFC 7807)."""

from app.schemas.problem import ProblemDetails, ValidationProblemDetails

NOT_FOUND = {
    404: {"model": ProblemDetails, "description": "Ресурс не знайдено (application/problem+json)"}
}
CONFLICT = {
    409: {
        "model": ProblemDetails,
        "description": "Конфлікт з поточним станом даних (application/problem+json)",
    }
}
UNPROCESSABLE = {
    422: {
        "model": ValidationProblemDetails,
        "description": "Помилка валідації або порушення бізнес-правила (application/problem+json)",
    }
}
