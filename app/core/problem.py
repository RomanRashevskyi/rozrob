"""Єдиний формат помилок за RFC 7807 (Problem Details for HTTP APIs).

Усі відповіді з помилками мають Content-Type: application/problem+json та поля
type, title, status, detail, instance (для помилок валідації додатково — errors).
"""

import logging
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import AppError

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
    """Деталі помилки йдуть лише в лог, клієнту — загальне повідомлення."""
    logger.error("Unhandled exception on %s %s", request.method, request.url.path, exc_info=exc)
    return problem_response(
        request,
        status_code=500,
        title="Internal Server Error",
        detail="An unexpected error occurred.",
        type_=f"{PROBLEM_TYPE_PREFIX}internal-error",
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
