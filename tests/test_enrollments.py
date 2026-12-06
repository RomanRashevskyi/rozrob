from httpx import AsyncClient

from tests.helpers import assert_problem, create_course


async def enroll(client: AsyncClient, student_id: int, course_id: int):
    payload = {"student_id": student_id, "course_id": course_id}
    return await client.post("/enrollments", json=payload)


async def test_enroll_student(client: AsyncClient, users: dict[str, int]) -> None:
    course = await create_course(client, users["teacher"])
    response = await enroll(client, users["student"], course["id"])
    assert response.status_code == 201
    body = response.json()
    assert body["student"]["id"] == users["student"]
    assert body["course"] == {"id": course["id"], "title": course["title"], "is_published": True}


async def test_duplicate_enrollment_conflicts(client: AsyncClient, users: dict[str, int]) -> None:
    course = await create_course(client, users["teacher"])
    assert (await enroll(client, users["student"], course["id"])).status_code == 201
    assert_problem(await enroll(client, users["student"], course["id"]), 409, "conflict")


async def test_only_students_can_enroll(client: AsyncClient, users: dict[str, int]) -> None:
    course = await create_course(client, users["teacher"])
    response = await enroll(client, users["teacher"], course["id"])
    assert_problem(response, 422, "business-rule-violation")


async def test_cannot_enroll_in_unpublished_course(
    client: AsyncClient, users: dict[str, int]
) -> None:
    course = await create_course(client, users["teacher"], is_published=False)
    response = await enroll(client, users["student"], course["id"])
    assert_problem(response, 422, "business-rule-violation")


async def test_enroll_missing_student_or_course(client: AsyncClient, users: dict[str, int]) -> None:
    course = await create_course(client, users["teacher"])
    assert_problem(await enroll(client, 999, course["id"]), 404, "not-found")
    assert_problem(await enroll(client, users["student"], 999), 404, "not-found")


async def test_list_enrollments_with_filters(client: AsyncClient, users: dict[str, int]) -> None:
    first = await create_course(client, users["teacher"], title="A")
    second = await create_course(client, users["teacher"], title="B")
    await enroll(client, users["student"], first["id"])
    await enroll(client, users["student"], second["id"])
    await enroll(client, users["student2"], first["id"])

    everything = (await client.get("/enrollments")).json()
    assert everything["total"] == 3

    mine = (await client.get("/enrollments", params={"student_id": users["student"]})).json()
    assert mine["total"] == 2
    assert all(item["student"]["id"] == users["student"] for item in mine["items"])

    in_first = (await client.get("/enrollments", params={"course_id": first["id"]})).json()
    assert in_first["total"] == 2


async def test_delete_enrollment(client: AsyncClient, users: dict[str, int]) -> None:
    course = await create_course(client, users["teacher"])
    enrollment = (await enroll(client, users["student"], course["id"])).json()

    assert (await client.delete(f"/enrollments/{enrollment['id']}")).status_code == 204
    assert_problem(await client.get(f"/enrollments/{enrollment['id']}"), 404)
    # після скасування можна записатися знову
    assert (await enroll(client, users["student"], course["id"])).status_code == 201
