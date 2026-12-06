from httpx import AsyncClient

from tests.helpers import assert_problem, create_course, create_lesson


async def test_order_index_is_assigned_automatically(
    client: AsyncClient, users: dict[str, int]
) -> None:
    course = await create_course(client, users["teacher"])
    first = await create_lesson(client, course["id"], title="One")
    second = await create_lesson(client, course["id"], title="Two")
    assert (first["order_index"], second["order_index"]) == (0, 1)
    assert first["material_url"] is None
    assert first["course_id"] == course["id"]


async def test_duplicate_order_index_conflicts(client: AsyncClient, users: dict[str, int]) -> None:
    course = await create_course(client, users["teacher"])
    await create_lesson(client, course["id"], order_index=5)
    response = await client.post(
        f"/courses/{course['id']}/lessons", json={"title": "Dup", "order_index": 5}
    )
    assert_problem(response, 409, "conflict")


async def test_same_order_index_in_different_courses_is_allowed(
    client: AsyncClient, users: dict[str, int]
) -> None:
    first = await create_course(client, users["teacher"], title="A")
    second = await create_course(client, users["teacher"], title="B")
    await create_lesson(client, first["id"], order_index=0)
    await create_lesson(client, second["id"], order_index=0)


async def test_lesson_for_missing_course(client: AsyncClient) -> None:
    response = await client.post("/courses/999/lessons", json={"title": "X"})
    assert_problem(response, 404, "not-found")


async def test_lesson_rejects_material_fields(client: AsyncClient, users: dict[str, int]) -> None:
    course = await create_course(client, users["teacher"])
    response = await client.post(
        f"/courses/{course['id']}/lessons",
        json={"title": "X", "material_url": "/etc/passwd"},
    )
    assert_problem(response, 422, "validation-error")


async def test_list_lessons_sorted_and_searchable(
    client: AsyncClient, users: dict[str, int]
) -> None:
    course = await create_course(client, users["teacher"])
    for title in ("Intro", "Loops", "Functions"):
        await create_lesson(client, course["id"], title=title)
    url = f"/courses/{course['id']}/lessons"

    default = (await client.get(url)).json()
    assert [lesson["title"] for lesson in default["items"]] == ["Intro", "Loops", "Functions"]

    reverse = (await client.get(url, params={"order": "desc"})).json()
    assert [lesson["title"] for lesson in reverse["items"]] == ["Functions", "Loops", "Intro"]

    found = (await client.get(url, params={"search": "loop"})).json()
    assert found["total"] == 1

    paged = (await client.get(url, params={"limit": 2})).json()
    assert len(paged["items"]) == 2
    assert paged["has_more"] is True


async def test_patch_lesson_and_order_conflict(client: AsyncClient, users: dict[str, int]) -> None:
    course = await create_course(client, users["teacher"])
    first = await create_lesson(client, course["id"], title="One")
    second = await create_lesson(client, course["id"], title="Two")

    ok = await client.patch(f"/lessons/{first['id']}", json={"title": "Renamed"})
    assert ok.status_code == 200
    assert ok.json()["title"] == "Renamed"

    conflict = await client.patch(f"/lessons/{second['id']}", json={"order_index": 0})
    assert_problem(conflict, 409, "conflict")


async def test_delete_lesson(client: AsyncClient, users: dict[str, int]) -> None:
    course = await create_course(client, users["teacher"])
    lesson = await create_lesson(client, course["id"])
    assert (await client.delete(f"/lessons/{lesson['id']}")).status_code == 204
    assert_problem(await client.get(f"/lessons/{lesson['id']}"), 404)
