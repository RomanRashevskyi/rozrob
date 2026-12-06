from httpx import AsyncClient

from tests.helpers import assert_problem, create_course, create_lesson


async def test_create_course(client: AsyncClient, users: dict[str, int]) -> None:
    response = await client.post(
        "/courses",
        json={
            "title": "Python",
            "description": "Intro",
            "teacher_id": users["teacher"],
            "is_published": True,
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Python"
    assert body["teacher"] == {"id": users["teacher"], "full_name": "Teacher"}
    assert body["lessons"] == []
    assert "email" not in body["teacher"]


async def test_create_course_unknown_teacher(client: AsyncClient) -> None:
    response = await client.post("/courses", json={"title": "X", "teacher_id": 999})
    assert_problem(response, 404, "not-found")


async def test_student_cannot_own_course(client: AsyncClient, users: dict[str, int]) -> None:
    response = await client.post("/courses", json={"title": "X", "teacher_id": users["student"]})
    assert_problem(response, 422, "business-rule-violation")


async def test_create_course_rejects_unknown_fields(
    client: AsyncClient, users: dict[str, int]
) -> None:
    response = await client.post(
        "/courses", json={"title": "X", "teacher_id": users["teacher"], "id": 100}
    )
    body = assert_problem(response, 422, "validation-error")
    assert body["errors"][0]["field"] == "body.id"


async def test_create_course_rejects_blank_title(
    client: AsyncClient, users: dict[str, int]
) -> None:
    response = await client.post("/courses", json={"title": "   ", "teacher_id": users["teacher"]})
    body = assert_problem(response, 422, "validation-error")
    assert body["errors"][0]["field"] == "body.title"


async def test_get_course_detail_includes_ordered_lessons(
    client: AsyncClient, users: dict[str, int]
) -> None:
    course = await create_course(client, users["teacher"])
    await create_lesson(client, course["id"], title="Second", order_index=1)
    await create_lesson(client, course["id"], title="First", order_index=0)

    response = await client.get(f"/courses/{course['id']}")
    assert response.status_code == 200
    assert [lesson["title"] for lesson in response.json()["lessons"]] == ["First", "Second"]


async def test_get_missing_course(client: AsyncClient) -> None:
    body = assert_problem(await client.get("/courses/999"), 404, "not-found")
    assert body["instance"] == "/courses/999"


async def test_list_courses_pagination(client: AsyncClient, users: dict[str, int]) -> None:
    for index in range(5):
        await create_course(client, users["teacher"], title=f"Course {index}")

    page = (await client.get("/courses", params={"limit": 2, "offset": 2})).json()
    assert len(page["items"]) == 2
    assert page["total"] == 5
    assert page["limit"] == 2
    assert page["offset"] == 2
    assert page["has_more"] is True

    last = (await client.get("/courses", params={"limit": 2, "offset": 4})).json()
    assert len(last["items"]) == 1
    assert last["has_more"] is False


async def test_list_courses_filters_and_search(client: AsyncClient, users: dict[str, int]) -> None:
    await create_course(client, users["teacher"], title="Python Basics", is_published=True)
    await create_course(client, users["teacher"], title="Advanced Python", is_published=False)
    await create_course(client, users["teacher"], title="Go Basics", is_published=True)

    drafts = (await client.get("/courses", params={"is_published": "false"})).json()
    assert [course["title"] for course in drafts["items"]] == ["Advanced Python"]

    found = (await client.get("/courses", params={"search": "python"})).json()
    assert found["total"] == 2

    by_teacher = (await client.get("/courses", params={"teacher_id": users["admin"]})).json()
    assert by_teacher["total"] == 0


async def test_list_courses_sorting(client: AsyncClient, users: dict[str, int]) -> None:
    for title in ("B", "A", "C"):
        await create_course(client, users["teacher"], title=title)

    asc = (await client.get("/courses", params={"sort_by": "title", "order": "asc"})).json()
    assert [course["title"] for course in asc["items"]] == ["A", "B", "C"]

    desc = (await client.get("/courses", params={"sort_by": "title", "order": "desc"})).json()
    assert [course["title"] for course in desc["items"]] == ["C", "B", "A"]


async def test_list_courses_rejects_unknown_sort_field(client: AsyncClient) -> None:
    response = await client.get("/courses", params={"sort_by": "password"})
    assert_problem(response, 422, "validation-error")


async def test_patch_course(client: AsyncClient, users: dict[str, int]) -> None:
    course = await create_course(client, users["teacher"], is_published=False)
    response = await client.patch(f"/courses/{course['id']}", json={"is_published": True})
    assert response.status_code == 200
    body = response.json()
    assert body["is_published"] is True
    assert body["title"] == course["title"]


async def test_patch_rejects_null_and_teacher_change(
    client: AsyncClient, users: dict[str, int]
) -> None:
    course = await create_course(client, users["teacher"])
    url = f"/courses/{course['id']}"
    assert_problem(await client.patch(url, json={"title": None}), 422, "validation-error")
    assert_problem(
        await client.patch(url, json={"teacher_id": users["admin"]}), 422, "validation-error"
    )


async def test_delete_course(client: AsyncClient, users: dict[str, int]) -> None:
    course = await create_course(client, users["teacher"])
    await create_lesson(client, course["id"])

    assert (await client.delete(f"/courses/{course['id']}")).status_code == 204
    assert_problem(await client.get(f"/courses/{course['id']}"), 404)
    assert_problem(await client.delete(f"/courses/{course['id']}"), 404)
