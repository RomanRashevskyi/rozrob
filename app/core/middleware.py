"""ASGI middleware: ліміт розміру тіла запиту та заголовки безпеки.

Реалізовано як чистий ASGI (не BaseHTTPMiddleware): відповіді й файли не буферизуються.
"""

import re

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings
from app.core.exceptions import RequestBodyTooLargeError

# ---------------------------------------------------------------------------
# Ліміт розміру тіла запиту
# ---------------------------------------------------------------------------

UPLOAD_PATH = re.compile(r"^/lessons/\d+/material$")


class BodySizeLimitMiddleware:
    """Відсікає надто великі запити ДО того, як застосунок почне їх обробляти.

    1. Якщо заголовок Content-Length перевищує ліміт — одразу 413, тіло не читається.
    2. Якщо розмір невідомий (chunked) або заголовок збрехав — байти рахуються під час
       читання потоку, і перевищення перериває запит (RequestBodyTooLargeError -> 413).
    Завантаження файлів мають власний, більший ліміт (MAX_UPLOAD_SIZE_MB + запас на multipart).
    Ліміт перевіряється до автентифікації: це дешева перша лінія оборони від DoS.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    @staticmethod
    def _limit_for(scope: Scope) -> int:
        if scope["method"] == "POST" and UPLOAD_PATH.match(scope["path"]):
            return settings.max_upload_request_bytes
        return settings.max_request_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit = self._limit_for(scope)
        declared = Headers(scope=scope).get("content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            response = JSONResponse(
                status_code=413,
                media_type="application/problem+json",
                content={
                    "type": "urn:olp:problem:payload-too-large",
                    "title": "Payload Too Large",
                    "status": 413,
                    "detail": f"Request body exceeds the limit of {limit} bytes",
                    "instance": scope["path"],
                },
            )
            await response(scope, receive, send)
            return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise RequestBodyTooLargeError(limit)
            return message

        await self.app(scope, limited_receive, send)


# ---------------------------------------------------------------------------
# Заголовки безпеки
# ---------------------------------------------------------------------------

BASE_HEADERS: tuple[tuple[str, str], ...] = (
    # браузер не «вгадує» MIME-тип (захист від виконання завантаженого файлу як скрипта)
    ("X-Content-Type-Options", "nosniff"),
    # заборона вбудовувати відповіді у <iframe> (clickjacking)
    ("X-Frame-Options", "DENY"),
    # не передавати URL-адресу в заголовку Referer на інші сайти
    ("Referrer-Policy", "no-referrer"),
    # вимкнути потужні API браузера, які цьому сервісу не потрібні
    ("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()"),
)

# Для JSON-відповідей API: ресурси не завантажуються взагалі, вбудовування заборонено.
JSON_CSP = "default-src 'none'; frame-ancestors 'none'"
JSON_CONTENT_TYPES = ("application/json", "application/problem+json")
HSTS_VALUE = "max-age=31536000; includeSubDomains"


class SecurityHeadersMiddleware:
    """Додає заголовки, якщо їх ще не виставив обробник (setdefault)."""

    def __init__(self, app: ASGIApp, *, hsts: bool = False) -> None:
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path: str = scope["path"]
        is_auth_path = path == "/auth" or path.startswith("/auth/")

        async def send_with_security_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in BASE_HEADERS:
                    headers.setdefault(name, value)
                if headers.get("content-type", "").startswith(JSON_CONTENT_TYPES):
                    headers.setdefault("Content-Security-Policy", JSON_CSP)
                if is_auth_path:  # відповіді з токенами не можна кешувати
                    headers.setdefault("Cache-Control", "no-store")
                    headers.setdefault("Pragma", "no-cache")
                if self.hsts:
                    headers.setdefault("Strict-Transport-Security", HSTS_VALUE)
            await send(message)

        await self.app(scope, receive, send_with_security_headers)
