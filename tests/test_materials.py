from pathlib import Path

import pytest
from httpx import AsyncClient

from app.core.config import settings
from tests.helpers import assert_problem, create_course, create_lesson

PDF = b"%PDF-1.4\n% test document\n%%EOF\n"
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64


def stored_files() -> list[Path]:
    root = Path(settings.upload_dir)
    return [path for path in root.rglob("*") if path.is_file()] if root.exists() else []


async def upload(client: AsyncClient, lesson_id: int, content: bytes, mime: str, name="file.bin"):
    return await client.post(
        f"/lessons/{lesson_id}/material", files={"file": (name, content, mime)}
    )


@pytest.fixture
async def lesson(client: AsyncClient, users: dict[str, int]) -> dict:
    course = await create_course(client, users["teacher"])
    return await create_lesson(client, course["id"])


async def test_upload_and_download_pdf(client: AsyncClient, lesson: dict) -> None:
    response = await upload(client, lesson["id"], PDF, "application/pdf", "../../evil.pdf")
    assert response.status_code == 200
    material_url = response.json()["material_url"]
    assert material_url.startswith(f"lessons/{lesson['id']}/")
    assert material_url.endswith(".pdf")
    assert "evil" not in material_url  # ім'я клієнта не використовується
    assert len(stored_files()) == 1

    download = await client.get(f"/lessons/{lesson['id']}/material")
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/pdf"
    assert download.content == PDF


async def test_upload_and_download_mp4(client: AsyncClient, lesson: dict) -> None:
    response = await upload(client, lesson["id"], MP4, "video/mp4")
    assert response.status_code == 200
    assert response.json()["material_url"].endswith(".mp4")

    download = await client.get(f"/lessons/{lesson['id']}/material")
    assert download.headers["content-type"] == "video/mp4"
    assert download.content == MP4


async def test_rejects_disallowed_mime_type(client: AsyncClient, lesson: dict) -> None:
    response = await upload(client, lesson["id"], b"just text", "text/plain", "notes.txt")
    assert_problem(response, 415, "unsupported-media-type")
    assert stored_files() == []


async def test_rejects_content_that_does_not_match_declared_type(
    client: AsyncClient, lesson: dict
) -> None:
    response = await upload(client, lesson["id"], b"<script>alert(1)</script>", "application/pdf")
    assert_problem(response, 415, "unsupported-media-type")
    assert stored_files() == []


async def test_rejects_empty_file(client: AsyncClient, lesson: dict) -> None:
    response = await upload(client, lesson["id"], b"", "application/pdf")
    assert_problem(response, 422, "business-rule-violation")


async def test_rejects_file_over_size_limit(
    client: AsyncClient, lesson: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "max_upload_size_mb", 1)
    too_big = b"%PDF-" + b"0" * (1024 * 1024)
    response = await upload(client, lesson["id"], too_big, "application/pdf")
    assert_problem(response, 413, "payload-too-large")
    assert stored_files() == []

    within_limit = b"%PDF-" + b"0" * 1024
    assert (await upload(client, lesson["id"], within_limit, "application/pdf")).status_code == 200


async def test_upload_to_missing_lesson(client: AsyncClient) -> None:
    response = await upload(client, 999, PDF, "application/pdf")
    assert_problem(response, 404, "not-found")
    assert stored_files() == []


async def test_new_upload_replaces_old_file(client: AsyncClient, lesson: dict) -> None:
    first = (await upload(client, lesson["id"], PDF, "application/pdf")).json()["material_url"]
    second = (await upload(client, lesson["id"], MP4, "video/mp4")).json()["material_url"]
    assert first != second
    assert len(stored_files()) == 1
    assert stored_files()[0].name == Path(second).name


async def test_download_without_material(client: AsyncClient, lesson: dict) -> None:
    assert_problem(await client.get(f"/lessons/{lesson['id']}/material"), 404, "not-found")


async def test_delete_material(client: AsyncClient, lesson: dict) -> None:
    await upload(client, lesson["id"], PDF, "application/pdf")
    assert (await client.delete(f"/lessons/{lesson['id']}/material")).status_code == 204
    assert stored_files() == []
    assert (await client.get(f"/lessons/{lesson['id']}")).json()["material_url"] is None
    assert_problem(await client.delete(f"/lessons/{lesson['id']}/material"), 404)


async def test_deleting_lesson_removes_file(client: AsyncClient, lesson: dict) -> None:
    await upload(client, lesson["id"], PDF, "application/pdf")
    assert len(stored_files()) == 1
    assert (await client.delete(f"/lessons/{lesson['id']}")).status_code == 204
    assert stored_files() == []


async def test_deleting_course_removes_files(client: AsyncClient, users: dict[str, int]) -> None:
    course = await create_course(client, users["teacher"])
    first = await create_lesson(client, course["id"], title="One")
    second = await create_lesson(client, course["id"], title="Two")
    await upload(client, first["id"], PDF, "application/pdf")
    await upload(client, second["id"], MP4, "video/mp4")
    assert len(stored_files()) == 2

    assert (await client.delete(f"/courses/{course['id']}")).status_code == 204
    assert stored_files() == []
