import logging

from httpx import AsyncClient

from tests.helpers import create_course, create_lesson, enroll

PDF = b"%PDF-1.4\n% test document\n%%EOF\n"
LOGGER = "app.tasks.notifications"


async def upload_pdf(client: AsyncClient, headers, lesson_id: int):
    return await client.post(
        f"/lessons/{lesson_id}/material",
        files={"file": ("doc.pdf", PDF, "application/pdf")},
        headers=headers,
    )


async def test_new_material_notifies_enrolled_students(client: AsyncClient, auth, caplog) -> None:
    course = await create_course(client, auth["teacher"])
    lesson = await create_lesson(client, auth["teacher"], course["id"], title="Loops")
    await enroll(client, auth["student"], course["id"])
    await enroll(client, auth["student2"], course["id"])

    with caplog.at_level(logging.INFO, logger=LOGGER):
        response = await upload_pdf(client, auth["teacher"], lesson["id"])

    assert response.status_code == 200
    assert "delivered to 2 enrolled students" in caplog.text
    assert "'Loops'" in caplog.text


async def test_notification_with_no_students(client: AsyncClient, auth, caplog) -> None:
    course = await create_course(client, auth["teacher"])
    lesson = await create_lesson(client, auth["teacher"], course["id"])

    with caplog.at_level(logging.INFO, logger=LOGGER):
        await upload_pdf(client, auth["teacher"], lesson["id"])

    assert "delivered to 0 enrolled students" in caplog.text


async def test_failed_upload_does_not_notify(client: AsyncClient, auth, caplog) -> None:
    course = await create_course(client, auth["teacher"])
    lesson = await create_lesson(client, auth["teacher"], course["id"])

    with caplog.at_level(logging.INFO, logger=LOGGER):
        response = await client.post(
            f"/lessons/{lesson['id']}/material",
            files={"file": ("a.txt", b"text", "text/plain")},
            headers=auth["teacher"],
        )

    assert response.status_code == 415
    assert "Notification" not in caplog.text


async def test_forbidden_upload_does_not_notify(client: AsyncClient, auth, caplog) -> None:
    course = await create_course(client, auth["teacher"])
    lesson = await create_lesson(client, auth["teacher"], course["id"])

    with caplog.at_level(logging.INFO, logger=LOGGER):
        response = await upload_pdf(client, auth["teacher2"], lesson["id"])

    assert response.status_code == 403
    assert "Notification" not in caplog.text
