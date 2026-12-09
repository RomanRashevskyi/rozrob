"""Матриця прав доступу: кожен ендпоінт × кожна роль -> очікуваний HTTP-статус.

Для кожної пари (ендпоінт, актор) сценарій створюється заново (БД очищається між тестами),
тож зміни стану одного випадку не впливають на інші.
"""

import pytest
import pytest_asyncio

from tests.helpers import create_course, create_lesson, enroll

PDF = b"%PDF-1.4\n%%EOF\n"
YOUTUBE_URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

# student записаний на `course`; teacher — власник усіх курсів сценарію; teacher2 — «чужий»
ACTORS = ("anon", "student", "student2", "teacher", "teacher2", "admin")

REQUESTS = {
    "me": lambda s: ("GET", "/auth/me", {}),
    "list_courses": lambda s: ("GET", "/courses", {}),
    "get_course": lambda s: ("GET", f"/courses/{s['course']}", {}),
    "get_draft_course": lambda s: ("GET", f"/courses/{s['draft']}", {}),
    "create_course": lambda s: ("POST", "/courses", {"json": {"title": "New"}}),
    "update_course": lambda s: ("PATCH", f"/courses/{s['course']}", {"json": {"title": "Renamed"}}),
    "delete_course": lambda s: ("DELETE", f"/courses/{s['course']}", {}),
    "list_lessons": lambda s: ("GET", f"/courses/{s['course']}/lessons", {}),
    "list_lessons_of_draft": lambda s: ("GET", f"/courses/{s['draft']}/lessons", {}),
    "get_lesson": lambda s: ("GET", f"/lessons/{s['lesson']}", {}),
    "get_lesson_of_draft": lambda s: ("GET", f"/lessons/{s['draft_lesson']}", {}),
    "create_lesson": lambda s: (
        "POST",
        f"/courses/{s['course']}/lessons",
        {"json": {"title": "New lesson"}},
    ),
    "update_lesson": lambda s: ("PATCH", f"/lessons/{s['lesson']}", {"json": {"title": "Renamed"}}),
    "delete_lesson": lambda s: ("DELETE", f"/lessons/{s['lesson']}", {}),
    "upload_material": lambda s: (
        "POST",
        f"/lessons/{s['lesson']}/material",
        {"files": {"file": ("a.pdf", PDF, "application/pdf")}},
    ),
    "download_material": lambda s: ("GET", f"/lessons/{s['lesson']}/material", {}),
    "delete_material": lambda s: ("DELETE", f"/lessons/{s['lesson']}/material", {}),
    "attach_video": lambda s: (
        "PUT",
        f"/lessons/{s['lesson']}/external-video",
        {"json": {"url": YOUTUBE_URL}},
    ),
    "detach_video": lambda s: ("DELETE", f"/lessons/{s['lesson']}/external-video", {}),
    "video_preview": lambda s: (
        "GET",
        "/external/video-metadata",
        {"params": {"url": YOUTUBE_URL}},
    ),
    "create_enrollment": lambda s: ("POST", "/enrollments", {"json": {"course_id": s["course2"]}}),
    "list_enrollments": lambda s: ("GET", "/enrollments", {}),
    "get_enrollment": lambda s: ("GET", f"/enrollments/{s['enrollment']}", {}),
    "delete_enrollment": lambda s: ("DELETE", f"/enrollments/{s['enrollment']}", {}),
    "change_role": lambda s: (
        "PATCH",
        f"/users/{s['student2_id']}/role",
        {"json": {"role": "teacher"}},
    ),
}

# очікувані статуси в порядку ACTORS: anon, student, student2, teacher, teacher2, admin
MATRIX = {
    "me": (401, 200, 200, 200, 200, 200),
    # --- курси ---
    "list_courses": (401, 200, 200, 200, 200, 200),
    "get_course": (401, 200, 200, 200, 200, 200),
    "get_draft_course": (401, 404, 404, 200, 404, 200),  # чужа чернетка прихована
    "create_course": (401, 403, 403, 201, 201, 201),
    "update_course": (401, 403, 403, 200, 403, 200),  # teacher2 — не власник
    "delete_course": (401, 403, 403, 204, 403, 204),
    # --- уроки ---
    "list_lessons": (401, 200, 200, 200, 200, 200),
    "list_lessons_of_draft": (401, 404, 404, 200, 404, 200),
    "get_lesson": (401, 200, 200, 200, 200, 200),
    "get_lesson_of_draft": (401, 404, 404, 200, 404, 200),
    "create_lesson": (401, 403, 403, 201, 403, 201),
    "update_lesson": (401, 403, 403, 200, 403, 200),
    "delete_lesson": (401, 403, 403, 204, 403, 204),
    # --- матеріали та зовнішнє відео ---
    "upload_material": (401, 403, 403, 200, 403, 200),
    "download_material": (401, 200, 200, 200, 200, 200),
    "delete_material": (401, 403, 403, 204, 403, 204),
    "attach_video": (401, 403, 403, 202, 403, 202),
    "detach_video": (401, 403, 403, 204, 403, 204),
    "video_preview": (401, 403, 403, 200, 200, 200),
    # --- записи на курси ---
    "create_enrollment": (401, 201, 201, 403, 403, 403),  # лише студенти
    "list_enrollments": (401, 200, 200, 200, 200, 200),  # вміст залежить від ролі
    "get_enrollment": (401, 200, 403, 200, 403, 200),
    "delete_enrollment": (401, 204, 403, 204, 403, 204),
    # --- користувачі ---
    "change_role": (401, 403, 403, 403, 403, 200),
}

CASES = [
    pytest.param(case, actor, expected, id=f"{case}-{actor}")
    for case, statuses in MATRIX.items()
    for actor, expected in zip(ACTORS, statuses, strict=True)
]


@pytest_asyncio.fixture
async def scenario(client, auth, users) -> dict[str, int]:
    teacher = auth["teacher"]
    course = await create_course(client, teacher, title="Published")
    draft = await create_course(client, teacher, title="Draft", is_published=False)
    course2 = await create_course(client, teacher, title="Second")
    lesson = await create_lesson(client, teacher, course["id"], title="L1")
    draft_lesson = await create_lesson(client, teacher, draft["id"], title="DL1")
    enrollment = (await enroll(client, auth["student"], course["id"])).json()

    uploaded = await client.post(
        f"/lessons/{lesson['id']}/material",
        files={"file": ("a.pdf", PDF, "application/pdf")},
        headers=teacher,
    )
    assert uploaded.status_code == 200, uploaded.text
    attached = await client.put(
        f"/lessons/{lesson['id']}/external-video", json={"url": YOUTUBE_URL}, headers=teacher
    )
    assert attached.status_code == 202, attached.text

    return {
        "course": course["id"],
        "draft": draft["id"],
        "course2": course2["id"],
        "lesson": lesson["id"],
        "draft_lesson": draft_lesson["id"],
        "enrollment": enrollment["id"],
        "student2_id": users["student2"],
    }


@pytest.mark.parametrize(("case", "actor", "expected"), CASES)
async def test_access_matrix(case, actor, expected, client, auth, scenario) -> None:
    method, url, kwargs = REQUESTS[case](scenario)
    headers = auth.get(actor, {})  # для anon заголовків немає

    response = await client.request(method, url, headers=headers, **kwargs)

    assert response.status_code == expected, (
        f"{actor} -> {method} {url}: expected {expected}, got {response.status_code}: "
        f"{response.text[:200]}"
    )


async def test_every_protected_route_is_covered_by_the_matrix(client) -> None:
    """Захист від забутого ендпоінта: усі маршрути, крім публічних, мають бути в матриці."""
    public = {
        ("GET", "/health"),
        ("POST", "/auth/register"),
        ("POST", "/auth/login"),
        ("POST", "/auth/refresh"),
        ("POST", "/auth/logout"),
        # потік OAuth2: початок і callback публічні (захищені state), див. test_oauth.py
        ("GET", "/auth/oauth/github/login"),
        ("GET", "/auth/oauth/github/callback"),
        # захищений, але залежить від налаштування OAuth: див. test_oauth.py::test_link_*
        ("POST", "/auth/oauth/github/link"),
    }
    schema = (await client.get("/openapi.json")).json()
    declared = {
        (method.upper(), path)
        for path, operations in schema["paths"].items()
        for method in operations
    }
    protected = declared - public

    # порівнюємо «форму» шляху: /courses/1/lessons і /courses/{course_id}/lessons збігаються
    sample = dict.fromkeys(
        ("course", "draft", "course2", "lesson", "draft_lesson", "enrollment", "student2_id"), 1
    )
    shapes_covered = set()
    for build in REQUESTS.values():
        method, url, _ = build(sample)
        shapes_covered.add((method, _shape(url)))
    shapes_declared = {(method, _shape(path)) for method, path in protected}
    missing = shapes_declared - shapes_covered
    assert not missing, f"Endpoints not covered by the access matrix: {sorted(missing)}"


def _shape(path: str) -> str:
    """/courses/1/lessons -> /courses/{}/lessons; /courses/{course_id}/lessons -> теж."""
    parts = []
    for part in path.split("/"):
        if part.isdigit() or (part.startswith("{") and part.endswith("}")):
            parts.append("{}")
        else:
            parts.append(part)
    return "/".join(parts)


async def test_public_endpoints_need_no_token(client) -> None:
    assert (await client.get("/health")).status_code == 200
    response = await client.post(
        "/auth/register",
        json={"email": "anon@test.dev", "password": "Passw0rd!x", "full_name": "Anon"},
    )
    assert response.status_code == 201
