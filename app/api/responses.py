"""Готові описи помилкових відповідей для OpenAPI (формат RFC 7807)."""

from app.schemas.problem import ProblemDetails, ValidationProblemDetails

UNAUTHORIZED = {
    401: {
        "model": ProblemDetails,
        "description": (
            "Відсутній, недійсний, прострочений або відкликаний токен / невірні облікові дані "
            "(application/problem+json, заголовок WWW-Authenticate: Bearer)"
        ),
    }
}
FORBIDDEN = {
    403: {
        "model": ProblemDetails,
        "description": (
            "Недостатньо прав: невідповідна роль або чужий ресурс (application/problem+json)"
        ),
    }
}
NOT_FOUND = {
    404: {
        "model": ProblemDetails,
        "description": (
            "Ресурс не знайдено або прихований від користувача, наприклад чужа чернетка "
            "(application/problem+json)"
        ),
    }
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
PAYLOAD_TOO_LARGE = {
    413: {
        "model": ProblemDetails,
        "description": "Файл перевищує MAX_UPLOAD_SIZE_MB (application/problem+json)",
    }
}
UNSUPPORTED_MEDIA = {
    415: {
        "model": ProblemDetails,
        "description": (
            "Дозволені лише application/pdf та video/mp4; вміст файлу має відповідати "
            "заявленому типу (application/problem+json)"
        ),
    }
}
BAD_GATEWAY = {
    502: {
        "model": ProblemDetails,
        "description": (
            "Зовнішній сервіс повернув помилку після всіх повторів (application/problem+json)"
        ),
    }
}
GATEWAY_TIMEOUT = {
    504: {
        "model": ProblemDetails,
        "description": "Зовнішній сервіс не відповів вчасно (application/problem+json)",
    }
}
