class AppError(Exception):
    """Базовий доменний виняток. На Етапі 2 буде мапитись на RFC 7807."""

    status_code: int = 500
    title: str = "Internal Server Error"

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail or self.title
        super().__init__(self.detail)


class NotFoundError(AppError):
    status_code = 404
    title = "Resource Not Found"


class ConflictError(AppError):
    status_code = 409
    title = "Conflict"
