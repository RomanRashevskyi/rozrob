import httpx
from httpx import AsyncClient

from tests.conftest import FakeOEmbed
from tests.helpers import assert_problem, create_course, create_lesson

YOUTUBE_URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


# --- GET /external/video-metadata (синхронний виклик із кешем) ---


async def test_video_metadata_success(client: AsyncClient, oembed: FakeOEmbed) -> None:
    response = await client.get("/external/video-metadata", params={"url": YOUTUBE_URL})
    assert response.status_code == 200
    assert response.headers["x-cache"] == "MISS"
    body = response.json()
    assert body["provider"] == "youtube"
    assert body["title"] == "Intro to Python"
    assert body["width"] == 480
    assert "html" not in body  # потенційно небезпечну розмітку не віддаємо

    request = oembed.requests[0]
    assert request.url.host == "www.youtube.com"
    assert request.url.params["url"] == YOUTUBE_URL
    assert request.url.params["format"] == "json"


async def test_video_metadata_uses_vimeo_endpoint(client: AsyncClient, oembed: FakeOEmbed) -> None:
    response = await client.get("/external/video-metadata", params={"url": "https://vimeo.com/1"})
    assert response.status_code == 200
    assert response.json()["provider"] == "vimeo"
    assert oembed.requests[0].url.host == "vimeo.com"


async def test_video_metadata_is_cached(client: AsyncClient, oembed: FakeOEmbed) -> None:
    first = await client.get("/external/video-metadata", params={"url": YOUTUBE_URL})
    second = await client.get("/external/video-metadata", params={"url": YOUTUBE_URL})

    assert first.headers["x-cache"] == "MISS"
    assert second.headers["x-cache"] == "HIT"
    assert second.json() == first.json()
    assert len(oembed.requests) == 1  # другий запит до провайдера не ходив


async def test_unsupported_host_is_rejected_without_network_call(
    client: AsyncClient, oembed: FakeOEmbed
) -> None:
    for url in ("https://evil.example/video", "https://youtube.com@evil.example/x"):
        response = await client.get("/external/video-metadata", params={"url": url})
        assert_problem(response, 422, "business-rule-violation")
    assert oembed.requests == []


async def test_provider_404_maps_to_not_found(client: AsyncClient, oembed: FakeOEmbed) -> None:
    oembed.queue.append(httpx.Response(404))
    response = await client.get("/external/video-metadata", params={"url": YOUTUBE_URL})
    assert_problem(response, 404, "not-found")
    assert len(oembed.requests) == 1  # 4xx не повторюється


async def test_transient_errors_are_retried(client: AsyncClient, oembed: FakeOEmbed) -> None:
    oembed.queue.extend([httpx.Response(503), httpx.Response(503)])
    response = await client.get("/external/video-metadata", params={"url": YOUTUBE_URL})
    assert response.status_code == 200
    assert len(oembed.requests) == 3  # 2 невдачі + успіх


async def test_gives_up_after_retries_with_502(client: AsyncClient, oembed: FakeOEmbed) -> None:
    oembed.queue.extend([httpx.Response(503) for _ in range(3)])
    response = await client.get("/external/video-metadata", params={"url": YOUTUBE_URL})
    assert_problem(response, 502, "external-service-error")
    assert len(oembed.requests) == 3


async def test_network_error_maps_to_502(client: AsyncClient, oembed: FakeOEmbed) -> None:
    oembed.queue.extend([httpx.ConnectError("boom") for _ in range(3)])
    response = await client.get("/external/video-metadata", params={"url": YOUTUBE_URL})
    assert_problem(response, 502, "external-service-error")


async def test_timeout_maps_to_504(client: AsyncClient, oembed: FakeOEmbed) -> None:
    oembed.queue.extend([httpx.ReadTimeout("slow") for _ in range(3)])
    response = await client.get("/external/video-metadata", params={"url": YOUTUBE_URL})
    assert_problem(response, 504, "external-service-timeout")
    assert len(oembed.requests) == 3


async def test_invalid_json_is_not_retried(client: AsyncClient, oembed: FakeOEmbed) -> None:
    oembed.queue.append(httpx.Response(200, text="<html>not json</html>"))
    response = await client.get("/external/video-metadata", params={"url": YOUTUBE_URL})
    assert_problem(response, 502, "external-service-error")
    assert len(oembed.requests) == 1


async def test_failures_are_not_cached(client: AsyncClient, oembed: FakeOEmbed) -> None:
    oembed.queue.extend([httpx.Response(503) for _ in range(3)])
    failed = await client.get("/external/video-metadata", params={"url": YOUTUBE_URL})
    assert failed.status_code == 502

    recovered = await client.get("/external/video-metadata", params={"url": YOUTUBE_URL})
    assert recovered.status_code == 200
    assert recovered.headers["x-cache"] == "MISS"


# --- PUT /lessons/{id}/external-video (фонова задача) ---


async def make_lesson(client: AsyncClient, users: dict[str, int]) -> dict:
    course = await create_course(client, users["teacher"])
    return await create_lesson(client, course["id"])


async def test_attach_video_returns_202_and_fills_metadata_in_background(
    client: AsyncClient, users: dict[str, int]
) -> None:
    lesson = await make_lesson(client, users)

    response = await client.put(
        f"/lessons/{lesson['id']}/external-video", json={"url": YOUTUBE_URL}
    )
    assert response.status_code == 202
    # відповідь формується ДО завершення фонової задачі
    assert response.json()["external_video_metadata"] == {"url": YOUTUBE_URL, "status": "pending"}

    stored = (await client.get(f"/lessons/{lesson['id']}")).json()["external_video_metadata"]
    assert stored["status"] == "ready"
    assert stored["url"] == YOUTUBE_URL
    assert stored["title"] == "Intro to Python"
    assert stored["provider"] == "youtube"
    assert "fetched_at" in stored
    assert "html" not in stored


async def test_background_failure_is_recorded_not_raised(
    client: AsyncClient, users: dict[str, int], oembed: FakeOEmbed
) -> None:
    lesson = await make_lesson(client, users)
    oembed.queue.extend([httpx.Response(503) for _ in range(3)])

    response = await client.put(
        f"/lessons/{lesson['id']}/external-video", json={"url": YOUTUBE_URL}
    )
    assert response.status_code == 202  # клієнт про збій у фоні одразу не дізнається

    stored = (await client.get(f"/lessons/{lesson['id']}")).json()["external_video_metadata"]
    assert stored["status"] == "failed"
    assert "503" in stored["error"]


async def test_attach_rejects_unsupported_url(client: AsyncClient, users: dict[str, int]) -> None:
    lesson = await make_lesson(client, users)
    response = await client.put(
        f"/lessons/{lesson['id']}/external-video", json={"url": "https://evil.example/v"}
    )
    body = assert_problem(response, 422, "validation-error")
    assert body["errors"][0]["field"] == "body.url"


async def test_attach_to_missing_lesson(client: AsyncClient) -> None:
    response = await client.put("/lessons/999/external-video", json={"url": YOUTUBE_URL})
    assert_problem(response, 404, "not-found")


async def test_detach_external_video(client: AsyncClient, users: dict[str, int]) -> None:
    lesson = await make_lesson(client, users)
    await client.put(f"/lessons/{lesson['id']}/external-video", json={"url": YOUTUBE_URL})

    assert (await client.delete(f"/lessons/{lesson['id']}/external-video")).status_code == 204
    assert (await client.get(f"/lessons/{lesson['id']}")).json()["external_video_metadata"] is None
    assert_problem(await client.delete(f"/lessons/{lesson['id']}/external-video"), 404)
