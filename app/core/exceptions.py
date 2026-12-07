class AppError(Exception):
    """Базовий доменний виняток. Мапиться на RFC 7807 у app/core/problem.py."""

    status_code: int = 500
    title: str = "Internal Server Error"
    problem_type: str = "internal-error"
    headers: dict[str, str] | None = None

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail or self.title
        super().__init__(self.detail)


class UnauthorizedError(AppError):
    """Відсутні або недійсні облікові дані (RFC 9110: 401 + WWW-Authenticate)."""

    status_code = 401
    title = "Unauthorized"
    problem_type = "unauthorized"
    headers = {"WWW-Authenticate": "Bearer"}


class NotFoundError(AppError):
    status_code = 404
    title = "Resource Not Found"
    problem_type = "not-found"


class ConflictError(AppError):
    status_code = 409
    title = "Conflict"
    problem_type = "conflict"


class BusinessRuleError(AppError):
    """Запит синтаксично коректний, але порушує бізнес-правило."""

    status_code = 422
    title = "Business Rule Violation"
    problem_type = "business-rule-violation"


class PayloadTooLargeError(AppError):
    status_code = 413
    title = "Payload Too Large"
    problem_type = "payload-too-large"


class UnsupportedMediaTypeError(AppError):
    status_code = 415
    title = "Unsupported Media Type"
    problem_type = "unsupported-media-type"


class ExternalServiceError(AppError):
    """Зовнішній сервіс недоступний або повернув некоректну відповідь."""

    status_code = 502
    title = "Bad Gateway"
    problem_type = "external-service-error"


class ExternalServiceTimeoutError(AppError):
    status_code = 504
    title = "Gateway Timeout"
    problem_type = "external-service-timeout"
