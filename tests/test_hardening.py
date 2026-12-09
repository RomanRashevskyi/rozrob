import logging

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.main import create_app
from tests.helpers import assert_problem


async def test_unhandled_exception_hides_internals_but_logs_them(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(settings, "debug", False)  # як у production
    app = create_app()

    async def boom():
        raise RuntimeError("db password=hunter2 at /srv/app/secret_module.py")

    app.add_api_route("/boom", boom)

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    with caplog.at_level(logging.ERROR, logger="app.core.problem"):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/boom")

    body = assert_problem(response, 500, "internal-error")
    text = response.text
    for leaked in ("hunter2", "RuntimeError", "secret_module", "Traceback", "/srv/app"):
        assert leaked not in text, f"'{leaked}' leaked to the client"

    # клієнт отримав лише код-посилання, а за ним у лозі є повні подробиці
    reference = body["detail"].rsplit("Reference: ", 1)[1]
    assert len(reference) == 12
    assert reference in caplog.text
    assert "hunter2" in caplog.text
    assert "Traceback" in caplog.text


async def test_validation_errors_do_not_echo_submitted_values(client: AsyncClient) -> None:
    secret = "SuperSecretValue123"
    response = await client.post(
        "/auth/register", json={"email": secret, "password": secret, "full_name": secret}
    )
    body = assert_problem(response, 422, "validation-error")
    assert secret not in response.text
    assert body["errors"]


async def test_docs_are_not_exposed_when_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "docs_enabled", False)
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert (await client.get(path)).status_code == 404


async def test_untrusted_host_header_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "allowed_hosts", "api.example.com,*.example.org")
    app = create_app()

    async def status_for(host: str) -> int:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url=f"http://{host}") as client:
            return (await client.get("/nope")).status_code

    assert await status_for("api.example.com") == 404  # дійшло до застосунку
    assert await status_for("eu.example.org") == 404  # wildcard-піддомен
    assert await status_for("evil.example") == 400  # Host header injection відсікається


async def test_any_host_is_accepted_when_wildcard(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "allowed_hosts", "*")
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://whatever") as client:
        assert (await client.get("/nope")).status_code == 404


async def test_json_body_requires_json_content_type(client: AsyncClient) -> None:
    """«Проста» форма з іншого сайту шле text/plain: такий запит не сприймається як JSON
    (додатковий бар'єр проти CSRF поверх відсутності cookie-автентифікації)."""
    response = await client.post(
        "/auth/login",
        content='{"email": "a@test.dev", "password": "x"}',
        headers={"Content-Type": "text/plain"},
    )
    assert_problem(response, 422, "validation-error")


async def test_errors_use_problem_json_everywhere(client: AsyncClient) -> None:
    for response in (
        await client.get("/nope"),  # 404 маршруту
        await client.delete("/health"),  # 405
        await client.get("/auth/me"),  # 401
    ):
        assert response.headers["content-type"].startswith("application/problem+json")
