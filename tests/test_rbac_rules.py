from httpx import AsyncClient

from tests.helpers import (
    assert_problem,
    bearer,
    create_course,
    create_lesson,
    login_user,
    register_user,
)


async def test_401_and_403_are_distinct(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"])
    url = f"/courses/{course['id']}"

    anonymous = await client.patch(url, json={"title": "x"})
    assert_problem(anonymous, 401, "unauthorized")
    assert anonymous.headers["www-authenticate"] == "Bearer"

    garbage = await client.patch(url, json={"title": "x"}, headers=bearer("not.a.jwt"))
    assert_problem(garbage, 401, "unauthorized")

    intruder = await client.patch(url, json={"title": "x"}, headers=auth["teacher2"])
    body = assert_problem(intruder, 403, "forbidden")
    assert "owner" in body["detail"]
    assert "www-authenticate" not in intruder.headers  # повторний вхід нічого не змінить

    student = await client.patch(url, json={"title": "x"}, headers=auth["student"])
    body = assert_problem(student, 403, "forbidden")
    assert "teacher" in body["detail"]


async def test_failed_patch_leaves_the_course_untouched(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"], title="Original")
    await client.patch(
        f"/courses/{course['id']}", json={"title": "Hacked"}, headers=auth["teacher2"]
    )
    await client.delete(f"/courses/{course['id']}", headers=auth["teacher2"])

    current = await client.get(f"/courses/{course['id']}", headers=auth["student"])
    assert current.json()["title"] == "Original"


async def test_course_owner_comes_from_the_token(
    client: AsyncClient, auth, users: dict[str, int]
) -> None:
    course = await create_course(client, auth["teacher2"])
    assert course["teacher"]["id"] == users["teacher2"]


async def test_admin_can_manage_any_course_and_lesson(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["teacher"])
    url = f"/courses/{course['id']}"

    lesson = await create_lesson(client, auth["admin"], course["id"], title="By admin")
    patched = await client.patch(url, json={"title": "Edited by admin"}, headers=auth["admin"])
    assert patched.status_code == 200
    lesson_patch = await client.patch(
        f"/lessons/{lesson['id']}", json={"title": "Edited"}, headers=auth["admin"]
    )
    assert lesson_patch.status_code == 200
    assert (await client.delete(url, headers=auth["admin"])).status_code == 204


async def test_teacher_cannot_manage_admins_course(client: AsyncClient, auth) -> None:
    course = await create_course(client, auth["admin"])
    response = await client.patch(
        f"/courses/{course['id']}", json={"title": "x"}, headers=auth["teacher"]
    )
    assert_problem(response, 403, "forbidden")


async def test_foreign_teacher_cannot_touch_lessons_of_published_course(
    client: AsyncClient, auth
) -> None:
    course = await create_course(client, auth["teacher"])
    lesson = await create_lesson(client, auth["teacher"], course["id"])
    add = await client.post(
        f"/courses/{course['id']}/lessons", json={"title": "Injected"}, headers=auth["teacher2"]
    )
    assert_problem(add, 403, "forbidden")
    edit = await client.patch(
        f"/lessons/{lesson['id']}", json={"title": "Injected"}, headers=auth["teacher2"]
    )
    assert_problem(edit, 403, "forbidden")


async def test_course_list_visibility_by_role(client: AsyncClient, auth) -> None:
    await create_course(client, auth["teacher"], title="T-pub")
    await create_course(client, auth["teacher"], title="T-draft", is_published=False)
    await create_course(client, auth["teacher2"], title="T2-pub")
    await create_course(client, auth["teacher2"], title="T2-draft", is_published=False)

    async def titles(role: str) -> set[str]:
        response = await client.get("/courses", params={"limit": 100}, headers=auth[role])
        assert response.status_code == 200
        return {course["title"] for course in response.json()["items"]}

    assert await titles("student") == {"T-pub", "T2-pub"}
    assert await titles("teacher") == {"T-pub", "T-draft", "T2-pub"}
    assert await titles("teacher2") == {"T-pub", "T2-pub", "T2-draft"}
    assert await titles("admin") == {"T-pub", "T-draft", "T2-pub", "T2-draft"}


async def test_total_counts_only_visible_courses(client: AsyncClient, auth) -> None:
    await create_course(client, auth["teacher"], title="Visible")
    await create_course(client, auth["teacher"], title="Hidden", is_published=False)
    page = (await client.get("/courses", headers=auth["student"])).json()
    assert page["total"] == 1  # чернетка не «просвічує» навіть у лічильнику


async def test_student_cannot_see_drafts_by_filtering(client: AsyncClient, auth) -> None:
    await create_course(client, auth["teacher"], is_published=False)
    response = await client.get(
        "/courses", params={"is_published": "false"}, headers=auth["student"]
    )
    assert response.json()["total"] == 0


async def test_hidden_draft_is_indistinguishable_from_missing_course(
    client: AsyncClient, auth
) -> None:
    draft = await create_course(client, auth["teacher"], is_published=False)
    hidden = await client.get(f"/courses/{draft['id']}", headers=auth["student"])
    missing = await client.get("/courses/99999", headers=auth["student"])
    assert_problem(hidden, 404, "not-found")
    assert_problem(missing, 404, "not-found")


async def test_role_change_takes_effect_immediately(client: AsyncClient, auth) -> None:
    registered = await register_user(client, email="newbie@test.dev")
    tokens = await login_user(client, email="newbie@test.dev")
    me = bearer(tokens["access_token"])
    body = {"title": "My course"}

    assert_problem(await client.post("/courses", json=body, headers=me), 403, "forbidden")

    promote = await client.patch(
        f"/users/{registered['id']}/role", json={"role": "teacher"}, headers=auth["admin"]
    )
    assert promote.status_code == 200
    assert promote.json()["role"] == "teacher"
    # той самий access-токен: роль береться з БД, а не з токена
    assert (await client.post("/courses", json=body, headers=me)).status_code == 201

    demote = await client.patch(
        f"/users/{registered['id']}/role", json={"role": "student"}, headers=auth["admin"]
    )
    assert demote.status_code == 200
    assert_problem(await client.post("/courses", json=body, headers=me), 403, "forbidden")


async def test_admin_cannot_change_own_role(client: AsyncClient, auth, users) -> None:
    response = await client.patch(
        f"/users/{users['admin']}/role", json={"role": "student"}, headers=auth["admin"]
    )
    assert_problem(response, 409, "conflict")


async def test_role_update_validation_and_missing_user(client: AsyncClient, auth) -> None:
    invalid = await client.patch("/users/1/role", json={"role": "superuser"}, headers=auth["admin"])
    assert_problem(invalid, 422, "validation-error")
    extra = await client.patch(
        "/users/1/role", json={"role": "teacher", "email": "x@y.dev"}, headers=auth["admin"]
    )
    assert_problem(extra, 422, "validation-error")
    missing = await client.patch("/users/999/role", json={"role": "teacher"}, headers=auth["admin"])
    assert_problem(missing, 404, "not-found")
