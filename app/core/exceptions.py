from starlette.exceptions import HTTPException as StarletteHTTPException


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


class ForbiddenError(AppError):
    """Користувача впізнано, але дії йому не дозволено (роль або чужий ресурс).
    На відміну від 401, повторна автентифікація нічого не змінить."""

    status_code = 403
    title = "Forbidden"
    problem_type = "forbidden"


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


class OAuthError(AppError):
    """Помилка потоку OAuth2: неправильний state, відмова користувача чи провайдера."""

    status_code = 400
    title = "OAuth Error"
    problem_type = "oauth-error"


class PayloadTooLargeError(AppError):
    status_code = 413
    title = "Payload Too Large"
    problem_type = "payload-too-large"


class RequestBodyTooLargeError(StarletteHTTPException):
    """Тіло запиту перевищило ліміт під час читання потоку.

    Це саме HTTPException (а не AppError): FastAPI перетворює будь-які інші винятки під час
    читання тіла на 400, а HTTPException пропускає без змін до обробника RFC 7807.
    """

    def __init__(self, limit_bytes: int) -> None:
        super().__init__(
            status_code=413, detail=f"Request body exceeds the limit of {limit_bytes} bytes"
        )


class UnsupportedMediaTypeError(AppError):
    status_code = 415
    title = "Unsupported Media Type"
    problem_type = "unsupported-media-type"


class TooManyRequestsError(AppError):
    """Перевищено ліміт частоти запитів (429 + Retry-After)."""

    status_code = 429
    title = "Too Many Requests"
    problem_type = "rate-limited"

    def __init__(self, retry_after: int, detail: str | None = None) -> None:
        super().__init__(detail or "Too many requests. Please try again later.")
        self.headers = {"Retry-After": str(max(1, retry_after))}


class ExternalServiceError(AppError):
    """Зовнішній сервіс недоступний або повернув некоректну відповідь."""

    status_code = 502
    title = "Bad Gateway"
    problem_type = "external-service-error"


class OAuthNotConfiguredError(AppError):
    status_code = 503
    title = "OAuth Not Configured"
    problem_type = "oauth-not-configured"


class ExternalServiceTimeoutError(AppError):
    status_code = 504
    title = "Gateway Timeout"
    problem_type = "external-service-timeout"
