"""Заголовки безпеки та CORS."""

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.applications import Starlette
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import Route

from app.core.config import settings
from app.core.middleware import SecurityHeadersMiddleware
from app.main import create_app

ALLOWED_ORIGIN = "https://app.example.com"


# --- middleware ізольовано (на мінімальному ASGI-застосунку) ---


async def _text(request):
    return PlainTextResponse("ok")


async def _json(request):
    return JSONResponse({"ok": True})


async def _problem(request):
    return JSONResponse({"ok": False}, media_type="application/problem+json")


async def _token(request):
    return JSONResponse({"access_token": "secret"})


async def _custom(request):
    return PlainTextResponse("x", headers={"X-Frame-Options": "SAMEORIGIN"})


def mini_client(*, hsts: bool = False) -> AsyncClient:
    app = Starlette(
        routes=[
            Route("/", _text),
            Route("/json", _json),
            Route("/problem", _problem),
            Route("/auth/token", _token),
            Route("/custom", _custom),
        ]
    )
    app.add_middleware(SecurityHeadersMiddleware, hsts=hsts)
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_base_security_headers_are_added() -> None:
    async with mini_client() as client:
        response = await client.get("/")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "camera=()" in response.headers["permissions-policy"]
    assert "strict-transport-security" not in response.headers
    assert "content-security-policy" not in response.headers  # лише для JSON


async def test_json_responses_get_a_strict_csp() -> None:
    async with mini_client() as client:
        for path in ("/json", "/problem"):
            response = await client.get(path)
            csp = response.headers["content-security-policy"]
            assert "default-src 'none'" in csp
            assert "frame-ancestors 'none'" in csp


async def test_auth_responses_are_not_cacheable() -> None:
    async with mini_client() as client:
        response = await client.get("/auth/token")
        other = await client.get("/json")
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["pragma"] == "no-cache"
    assert "cache-control" not in other.headers


async def test_hsts_only_when_enabled() -> None:
    async with mini_client(hsts=True) as client:
        response = await client.get("/")
    assert "max-age=31536000" in response.headers["strict-transport-security"]


async def test_handler_headers_are_not_overridden() -> None:
    async with mini_client() as client:
        response = await client.get("/custom")
    assert response.headers["x-frame-options"] == "SAMEORIGIN"


# --- у складі застосунку ---


async def test_application_responses_carry_security_headers(client: AsyncClient) -> None:
    for path in ("/health", "/nope", "/auth/me"):  # 200, 404, 401 — усі однаково
        response = await client.get(path)
        assert response.headers["x-content-type-options"] == "nosniff", path
        assert response.headers["x-frame-options"] == "DENY", path
        assert "default-src 'none'" in response.headers["content-security-policy"], path
    assert "strict-transport-security" not in (await client.get("/health")).headers  # лише prod


async def test_login_response_is_not_cacheable(client: AsyncClient) -> None:
    response = await client.post("/auth/login", json={"email": "a@test.dev", "password": "x"})
    assert response.headers["cache-control"] == "no-store"


# --- CORS ---


@pytest.fixture
def cors_client(monkeypatch: pytest.MonkeyPatch) -> AsyncClient:
    monkeypatch.setattr(settings, "cors_allowed_origins", f"{ALLOWED_ORIGIN},http://localhost:3000")
    app = create_app()
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_preflight_from_allowed_origin(cors_client: AsyncClient) -> None:
    async with cors_client as client:
        response = await client.options(
            "/courses",
            headers={
                "Origin": ALLOWED_ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization, content-type",
            },
        )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    allowed_headers = response.headers["access-control-allow-headers"].lower()
    assert "authorization" in allowed_headers
    assert "content-type" in allowed_headers
    assert "POST" in response.headers["access-control-allow-methods"]
    assert response.headers["access-control-max-age"] == "600"
    # токени йдуть у заголовку Authorization, cookie не використовуються
    assert "access-control-allow-credentials" not in response.headers


async def test_preflight_from_unknown_origin_is_rejected(cors_client: AsyncClient) -> None:
    async with cors_client as client:
        response = await client.options(
            "/courses",
            headers={
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "POST",
            },
        )
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


async def test_preflight_with_unlisted_header_is_rejected(cors_client: AsyncClient) -> None:
    async with cors_client as client:
        response = await client.options(
            "/courses",
            headers={
                "Origin": ALLOWED_ORIGIN,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "x-evil-header",
            },
        )
    assert response.status_code == 400


async def test_simple_request_gets_cors_headers_only_for_allowed_origin(
    cors_client: AsyncClient,
) -> None:
    async with cors_client as client:
        allowed = await client.get("/nope", headers={"Origin": ALLOWED_ORIGIN})
        denied = await client.get("/nope", headers={"Origin": "https://evil.example"})
    assert allowed.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert "origin" in allowed.headers["vary"].lower()
    assert "access-control-allow-origin" not in denied.headers


async def test_cors_is_disabled_without_configured_origins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "cors_allowed_origins", "")
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/nope", headers={"Origin": ALLOWED_ORIGIN})
    assert "access-control-allow-origin" not in response.headers
