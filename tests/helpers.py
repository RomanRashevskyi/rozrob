from httpx import AsyncClient

STRONG_PASSWORD = "Passw0rd!x"


async def create_course(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    title: str = "Python Basics",
    description: str = "Intro",
    is_published: bool = True,
) -> dict:
    response = await client.post(
        "/courses",
        json={"title": title, "description": description, "is_published": is_published},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_lesson(
    client: AsyncClient,
    headers: dict[str, str],
    course_id: int,
    *,
    title: str = "Lesson",
    **extra,
) -> dict:
    response = await client.post(
        f"/courses/{course_id}/lessons", json={"title": title, **extra}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


async def enroll(client: AsyncClient, headers: dict[str, str], course_id: int):
    return await client.post("/enrollments", json={"course_id": course_id}, headers=headers)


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
