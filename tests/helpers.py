from httpx import AsyncClient

STRONG_PASSWORD = "Passw0rd!x"


async def create_course(
    client: AsyncClient,
    teacher_id: int,
    *,
    title: str = "Python Basics",
    description: str = "Intro",
    is_published: bool = True,
) -> dict:
    response = await client.post(
        "/courses",
        json={
            "title": title,
            "description": description,
            "teacher_id": teacher_id,
            "is_published": is_published,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_lesson(
    client: AsyncClient, course_id: int, *, title: str = "Lesson", **extra
) -> dict:
    response = await client.post(f"/courses/{course_id}/lessons", json={"title": title, **extra})
    assert response.status_code == 201, response.text
    return response.json()


async def enroll(client: AsyncClient, student_id: int, course_id: int):
    payload = {"student_id": student_id, "course_id": course_id}
    return await client.post("/enrollments", json=payload)


async def register_user(
    client: AsyncClient,
    email: str = "user@test.dev",
    password: str = STRONG_PASSWORD,
    full_name: str = "Test User",
) -> dict:
    response = await client.post(
        "/auth/register", json={"email": email, "password": password, "full_name": full_name}
    )
    assert response.status_code == 201, response.text
    return response.json()


async def login_user(
    client: AsyncClient, email: str = "user@test.dev", password: str = STRONG_PASSWORD
) -> dict:
    response = await client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def assert_problem(response, status_code: int, problem_type: str | None = None) -> dict:
    """Перевіряє, що відповідь відповідає RFC 7807."""
    assert response.status_code == status_code, response.text
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    for key in ("type", "title", "status", "detail", "instance"):
        assert key in body, f"missing '{key}' in problem details"
    assert body["status"] == status_code
    if problem_type:
        assert body["type"] == f"urn:olp:problem:{problem_type}"
    return body
