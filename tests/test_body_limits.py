import pytest
from httpx import AsyncClient

from app.core.config import settings
from tests.helpers import assert_problem


async def test_oversized_json_body_is_rejected_by_content_length(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "max_request_body_kb", 1)
    payload = {"email": "a@test.dev", "password": "x" * 2048}

    response = await client.post("/auth/login", json=payload)

    body = assert_problem(response, 413, "payload-too-large")
    assert body["instance"] == "/auth/login"
    assert response.headers["x-content-type-options"] == "nosniff"  # заголовки безпеки є і тут


async def test_streamed_body_without_content_length_is_cut_off(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "max_request_body_kb", 1)

    async def chunks():
        for _ in range(3):  # 3 × 700 байт без заголовка Content-Length (chunked)
            yield b"x" * 700

    response = await client.post(
        "/auth/login", content=chunks(), headers={"Content-Type": "application/json"}
    )
    assert_problem(response, 413, "payload-too-large")


async def test_body_within_the_limit_is_processed(client: AsyncClient) -> None:
    response = await client.post(
        "/auth/login", json={"email": "a@test.dev", "password": "Wr0ng-password"}
    )
    assert response.status_code == 401  # дійшло до логіки входу


async def test_upload_limit_is_enforced_before_authentication(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "max_upload_size_mb", 1)  # запит ≤ 1 МБ + запас на multipart
    big = b"%PDF-" + b"0" * (3 * 1024 * 1024)

    response = await client.post(  # навіть без токена: ліміт перевіряється першим
        "/lessons/1/material", files={"file": ("a.pdf", big, "application/pdf")}
    )
    assert_problem(response, 413, "payload-too-large")


async def test_limit_applies_to_the_declared_route_only(
    client: AsyncClient, auth, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ліміт JSON-запитів малий, але файл більший за нього при завантаженні проходить."""
    from tests.helpers import create_course, create_lesson

    course = await create_course(client, auth["teacher"])
    lesson = await create_lesson(client, auth["teacher"], course["id"])
    monkeypatch.setattr(settings, "max_request_body_kb", 1)

    pdf = b"%PDF-" + b"0" * (200 * 1024)  # 200 КБ >> 1 КБ ліміту JSON
    response = await client.post(
        f"/lessons/{lesson['id']}/material",
        files={"file": ("a.pdf", pdf, "application/pdf")},
        headers=auth["teacher"],
    )
    assert response.status_code == 200


async def test_get_requests_are_not_affected(client: AsyncClient) -> None:
    assert (await client.get("/health")).status_code == 200
