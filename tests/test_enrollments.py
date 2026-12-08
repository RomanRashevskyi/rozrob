from httpx import AsyncClient

from tests.helpers import assert_problem, create_course, enroll


async def test_student_enrolls_themselves(client: AsyncClient, auth, users: dict[str, int]) -> None:
    course = await create_course(client, auth["teacher"])
    response = await enroll(client, auth["student"], course["id"])
    assert response.status_code == 201
    body = response.json()
    assert body["student"]["id"] == users["student"]  # береться з токена
    assert body["course"] == {"id": course["id"], "title": course["title"], "is_published": True}


async def test_enrollment_body_cannot_name_another_student(
    client: AsyncClient, auth, users: dict[str, int]
) -> None:
    """Mass Assignment: записати іншого студента через тіло запиту неможливо."""
    course = await create_course(client, auth["teacher"])
    response = await client.post(
        "/enrollments",
        json={"course_id": course["id"], "student_id": users["student2"]},
        headers=auth["student"],
    )
    body = assert_problem(response, 422, "validation-error")
    assert body["errors"][0]["field"] == "body.student_id"


async def test_duplicate_enrollment_conflicts(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"])
    assert (await enroll(client, auth["student"], course["id"])).status_code == 201
    assert_problem(await enroll(client, auth["student"], course["id"]), 409, "conflict")


async def test_only_students_can_enroll(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"])
    for role in ("teacher", "teacher2", "admin"):
        assert_problem(await enroll(client, auth[role], course["id"]), 403, "forbidden")


async def test_cannot_enroll_in_unpublished_course(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"], is_published=False)
    assert_problem(await enroll(client, auth["student"], course["id"]), 404, "not-found")


async def test_enroll_in_missing_course(client: AsyncClient, auth) -> None:
    assert_problem(await enroll(client, auth["student"], 999), 404, "not-found")


async def test_list_enrollments_is_scoped_by_role(
    client: AsyncClient, auth, users: dict[str, int]
) -> None:
    first = await create_course(client, auth["teacher"], title="A")
    other = await create_course(client, auth["teacher2"], title="B")
    await enroll(client, auth["student"], first["id"])
    await enroll(client, auth["student"], other["id"])
    await enroll(client, auth["student2"], first["id"])

    async def listing(role: str, **params) -> dict:
        response = await client.get("/enrollments", params=params, headers=auth[role])
        assert response.status_code == 200, response.text
        return response.json()

    student = await listing("student")
    assert student["total"] == 2
    assert all(item["student"]["id"] == users["student"] for item in student["items"])

    teacher = await listing("teacher")
    assert teacher["total"] == 2
    assert all(item["course"]["id"] == first["id"] for item in teacher["items"])

    assert (await listing("teacher2"))["total"] == 1
    assert (await listing("admin"))["total"] == 3

    # фільтри працюють у межах дозволеного
    assert (await listing("admin", student_id=users["student"]))["total"] == 2
    assert (await listing("teacher", course_id=other["id"]))["total"] == 0


async def test_student_cannot_list_other_students_enrollments(
    client: AsyncClient, auth, users: dict[str, int]
) -> None:
    response = await client.get(
        "/enrollments", params={"student_id": users["student2"]}, headers=auth["student"]
    )
    assert_problem(response, 403, "forbidden")


async def test_enrollment_detail_access(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"])
    enrollment = (await enroll(client, auth["student"], course["id"])).json()
    url = f"/enrollments/{enrollment['id']}"

    for role in ("student", "teacher", "admin"):
        assert (await client.get(url, headers=auth[role])).status_code == 200
    for role in ("student2", "teacher2"):
        assert_problem(await client.get(url, headers=auth[role]), 403, "forbidden")
    assert_problem(await client.get("/enrollments/999", headers=auth["admin"]), 404)


async def test_delete_enrollment_and_enroll_again(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"])
    enrollment = (await enroll(client, auth["student"], course["id"])).json()
    url = f"/enrollments/{enrollment['id']}"

    assert_problem(await client.delete(url, headers=auth["student2"]), 403, "forbidden")
    assert (await client.delete(url, headers=auth["student"])).status_code == 204
    assert_problem(await client.get(url, headers=auth["admin"]), 404)
    # після скасування можна записатися знову
    assert (await enroll(client, auth["student"], course["id"])).status_code == 201
