from httpx import AsyncClient

from tests.helpers import assert_problem, create_course, create_lesson


async def test_create_course_owner_comes_from_token(
    client: AsyncClient, auth, users: dict[str, int]
) -> None:
    response = await client.post(
        "/courses",
        json={"title": "Python", "description": "Intro", "is_published": True},
        headers=auth["teacher"],
    )
    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Python"
    assert body["teacher"] == {"id": users["teacher"], "full_name": "Teacher"}
    assert body["lessons"] == []
    assert "email" not in body["teacher"]


async def test_admin_can_create_course_and_becomes_its_owner(
    client: AsyncClient, auth, users: dict[str, int]
) -> None:
    response = await client.post("/courses", json={"title": "Admin course"}, headers=auth["admin"])
    assert response.status_code == 201
    assert response.json()["teacher"]["id"] == users["admin"]


async def test_create_course_rejects_teacher_id_in_body(
    client: AsyncClient, auth, users: dict[str, int]
) -> None:
    """Mass Assignment: автора не можна підмінити через тіло запиту."""
    response = await client.post(
        "/courses",
        json={"title": "X", "teacher_id": users["teacher2"]},
        headers=auth["teacher"],
    )
    body = assert_problem(response, 422, "validation-error")
    assert body["errors"][0]["field"] == "body.teacher_id"


async def test_create_course_rejects_unknown_fields(client: AsyncClient, auth) -> None:
    response = await client.post(
        "/courses", json={"title": "X", "id": 100}, headers=auth["teacher"]
    )
    body = assert_problem(response, 422, "validation-error")
    assert body["errors"][0]["field"] == "body.id"


async def test_create_course_rejects_blank_title(client: AsyncClient, auth) -> None:
    response = await client.post("/courses", json={"title": "   "}, headers=auth["teacher"])
    body = assert_problem(response, 422, "validation-error")
    assert body["errors"][0]["field"] == "body.title"


async def test_get_course_detail_includes_ordered_lessons(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"])
    await create_lesson(client, auth["teacher"], course["id"], title="Second", order_index=1)
    await create_lesson(client, auth["teacher"], course["id"], title="First", order_index=0)

    response = await client.get(f"/courses/{course['id']}", headers=auth["student"])
    assert response.status_code == 200
    assert [lesson["title"] for lesson in response.json()["lessons"]] == ["First", "Second"]


async def test_get_missing_course(client: AsyncClient, auth) -> None:
    body = assert_problem(await client.get("/courses/999", headers=auth["student"]), 404)
    assert body["instance"] == "/courses/999"


async def test_list_courses_pagination(client: AsyncClient, auth) -> None:
    for index in range(5):
        await create_course(client, auth["teacher"], title=f"Course {index}")

    params = {"limit": 2, "offset": 2}
    page = (await client.get("/courses", params=params, headers=auth["student"])).json()
    assert len(page["items"]) == 2
    assert page["total"] == 5
    assert page["limit"] == 2
    assert page["offset"] == 2
    assert page["has_more"] is True

    params = {"limit": 2, "offset": 4}
    last = (await client.get("/courses", params=params, headers=auth["student"])).json()
    assert len(last["items"]) == 1
    assert last["has_more"] is False


async def test_list_courses_filters_and_search(client: AsyncClient, auth, users) -> None:
    teacher = auth["teacher"]
    await create_course(client, teacher, title="Python Basics", is_published=True)
    await create_course(client, teacher, title="Advanced Python", is_published=False)
    await create_course(client, teacher, title="Go Basics", is_published=True)

    # викладач-власник бачить свою чернетку
    drafts = await client.get("/courses", params={"is_published": "false"}, headers=teacher)
    assert [course["title"] for course in drafts.json()["items"]] == ["Advanced Python"]

    found = (await client.get("/courses", params={"search": "python"}, headers=teacher)).json()
    assert found["total"] == 2

    by_admin = (
        await client.get("/courses", params={"teacher_id": users["admin"]}, headers=teacher)
    ).json()
    assert by_admin["total"] == 0


async def test_list_courses_sorting(client: AsyncClient, auth) -> None:
    for title in ("B", "A", "C"):
        await create_course(client, auth["teacher"], title=title)
    headers = auth["student"]

    asc = await client.get("/courses", params={"sort_by": "title", "order": "asc"}, headers=headers)
    assert [course["title"] for course in asc.json()["items"]] == ["A", "B", "C"]

    desc = await client.get(
        "/courses", params={"sort_by": "title", "order": "desc"}, headers=headers
    )
    assert [course["title"] for course in desc.json()["items"]] == ["C", "B", "A"]


async def test_list_courses_rejects_unknown_sort_field(client: AsyncClient, auth) -> None:
    response = await client.get("/courses", params={"sort_by": "password"}, headers=auth["student"])
    assert_problem(response, 422, "validation-error")


async def test_patch_course(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"], is_published=False)
    response = await client.patch(
        f"/courses/{course['id']}", json={"is_published": True}, headers=auth["teacher"]
    )
    assert response.status_code == 200
    body = response.json()
    assert body["is_published"] is True
    assert body["title"] == course["title"]


async def test_patch_rejects_null_and_teacher_change(
    client: AsyncClient, auth, users: dict[str, int]
) -> None:
    course = await create_course(client, auth["teacher"])
    url = f"/courses/{course['id']}"
    null_title = await client.patch(url, json={"title": None}, headers=auth["teacher"])
    assert_problem(null_title, 422, "validation-error")
    new_owner = await client.patch(
        url, json={"teacher_id": users["admin"]}, headers=auth["teacher"]
    )
    assert_problem(new_owner, 422, "validation-error")


async def test_delete_course(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"])
    await create_lesson(client, auth["teacher"], course["id"])
    url = f"/courses/{course['id']}"

    assert (await client.delete(url, headers=auth["teacher"])).status_code == 204
    assert_problem(await client.get(url, headers=auth["teacher"]), 404)
    assert_problem(await client.delete(url, headers=auth["teacher"]), 404)
