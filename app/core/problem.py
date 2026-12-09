"""Єдиний формат помилок за RFC 7807 (Problem Details for HTTP APIs).

Усі відповіді з помилками мають Content-Type: application/problem+json та поля
type, title, status, detail, instance (для помилок валідації додатково — errors).
Деталі внутрішніх збоїв клієнту не показуються: лише код-посилання, а повний стектрейс іде в лог.
"""

import logging
import uuid
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import AppError, RequestBodyTooLargeError

logger = logging.getLogger(__name__)

PROBLEM_MEDIA_TYPE = "application/problem+json"
PROBLEM_TYPE_PREFIX = "urn:olp:problem:"


def problem_response(
    request: Request,
    *,
    status_code: int,
    title: str,
    detail: str,
    type_: str = "about:blank",
    errors: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": type_,
        "title": title,
        "status": status_code,
        "detail": detail,
        "instance": request.url.path,
    }
    if errors is not None:
        body["errors"] = errors
    return JSONResponse(
        status_code=status_code,
        content=body,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=headers,
    )


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return problem_response(
        request,
        status_code=exc.status_code,
        title=exc.title,
        detail=exc.detail,
        type_=f"{PROBLEM_TYPE_PREFIX}{exc.problem_type}",
        headers=exc.headers,
    )


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [
        {
            "field": ".".join(str(part) for part in err["loc"]),
            "message": err["msg"],
            "code": err["type"],
        }
        for err in exc.errors()
    ]
    return problem_response(
        request,
        status_code=422,
        title="Validation Error",
        detail="Request validation failed. See 'errors' for details.",
        type_=f"{PROBLEM_TYPE_PREFIX}validation-error",
        errors=errors,
    )


async def body_too_large_handler(request: Request, exc: RequestBodyTooLargeError) -> JSONResponse:
    return problem_response(
        request,
        status_code=413,
        title="Payload Too Large",
        detail=exc.detail,
        type_=f"{PROBLEM_TYPE_PREFIX}payload-too-large",
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """404 для неіснуючих маршрутів, 405 тощо."""
    try:
        title = HTTPStatus(exc.status_code).phrase
    except ValueError:
        title = "HTTP Error"
    return problem_response(
        request,
        status_code=exc.status_code,
        title=title,
        detail=str(exc.detail),
        headers=getattr(exc, "headers", None),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Клієнт отримує лише загальне повідомлення та код-посилання. Тип винятку, його текст і
    стектрейс (там можуть бути шляхи, SQL, секрети) потрапляють виключно в серверний лог."""
    reference = uuid.uuid4().hex[:12]
    logger.error(
        "Unhandled exception [ref=%s] on %s %s",
        reference,
        request.method,
        request.url.path,
        exc_info=exc,
    )
    return problem_response(
        request,
        status_code=500,
        title="Internal Server Error",
        detail=f"An unexpected error occurred. Reference: {reference}",
        type_=f"{PROBLEM_TYPE_PREFIX}internal-error",
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(RequestBodyTooLargeError, body_too_large_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
