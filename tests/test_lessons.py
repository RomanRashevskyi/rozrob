from httpx import AsyncClient

from tests.helpers import assert_problem, create_course, create_lesson


async def test_order_index_is_assigned_automatically(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"])
    first = await create_lesson(client, auth["teacher"], course["id"], title="One")
    second = await create_lesson(client, auth["teacher"], course["id"], title="Two")
    assert (first["order_index"], second["order_index"]) == (0, 1)
    assert first["material_url"] is None
    assert first["course_id"] == course["id"]


async def test_duplicate_order_index_conflicts(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"])
    await create_lesson(client, auth["teacher"], course["id"], order_index=5)
    response = await client.post(
        f"/courses/{course['id']}/lessons",
        json={"title": "Dup", "order_index": 5},
        headers=auth["teacher"],
    )
    assert_problem(response, 409, "conflict")


async def test_same_order_index_in_different_courses_is_allowed(client: AsyncClient, auth) -> None:
    first = await create_course(client, auth["teacher"], title="A")
    second = await create_course(client, auth["teacher"], title="B")
    await create_lesson(client, auth["teacher"], first["id"], order_index=0)
    await create_lesson(client, auth["teacher"], second["id"], order_index=0)


async def test_lesson_for_missing_course(client: AsyncClient, auth) -> None:
    response = await client.post(
        "/courses/999/lessons", json={"title": "X"}, headers=auth["teacher"]
    )
    assert_problem(response, 404, "not-found")


async def test_lesson_rejects_material_fields(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"])
    response = await client.post(
        f"/courses/{course['id']}/lessons",
        json={"title": "X", "material_url": "/etc/passwd"},
        headers=auth["teacher"],
    )
    assert_problem(response, 422, "validation-error")


async def test_list_lessons_sorted_and_searchable(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"])
    for title in ("Intro", "Loops", "Functions"):
        await create_lesson(client, auth["teacher"], course["id"], title=title)
    url = f"/courses/{course['id']}/lessons"
    headers = auth["student"]

    default = (await client.get(url, headers=headers)).json()
    assert [lesson["title"] for lesson in default["items"]] == ["Intro", "Loops", "Functions"]

    reverse = (await client.get(url, params={"order": "desc"}, headers=headers)).json()
    assert [lesson["title"] for lesson in reverse["items"]] == ["Functions", "Loops", "Intro"]

    found = (await client.get(url, params={"search": "loop"}, headers=headers)).json()
    assert found["total"] == 1

    paged = (await client.get(url, params={"limit": 2}, headers=headers)).json()
    assert len(paged["items"]) == 2
    assert paged["has_more"] is True


async def test_patch_lesson_and_order_conflict(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"])
    first = await create_lesson(client, auth["teacher"], course["id"], title="One")
    second = await create_lesson(client, auth["teacher"], course["id"], title="Two")

    ok = await client.patch(
        f"/lessons/{first['id']}", json={"title": "Renamed"}, headers=auth["teacher"]
    )
    assert ok.status_code == 200
    assert ok.json()["title"] == "Renamed"

    conflict = await client.patch(
        f"/lessons/{second['id']}", json={"order_index": 0}, headers=auth["teacher"]
    )
    assert_problem(conflict, 409, "conflict")


async def test_delete_lesson(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"])
    lesson = await create_lesson(client, auth["teacher"], course["id"])
    url = f"/lessons/{lesson['id']}"
    assert (await client.delete(url, headers=auth["teacher"])).status_code == 204
    assert_problem(await client.get(url, headers=auth["teacher"]), 404)
