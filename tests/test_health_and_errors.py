from httpx import AsyncClient

from tests.helpers import assert_problem


async def test_health_is_public_and_ok(client: AsyncClient) -> None:
    response = await client.get("/health")  # без токена
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "up"
    assert body["environment"] == "test"


async def test_unknown_route_returns_problem_details(client: AsyncClient) -> None:
    response = await client.get("/nope")
    body = assert_problem(response, 404)
    assert body["instance"] == "/nope"


async def test_validation_error_lists_fields(client: AsyncClient, auth) -> None:
    response = await client.get("/courses", params={"limit": 500}, headers=auth["student"])
    body = assert_problem(response, 422, "validation-error")
    assert body["errors"][0]["field"] == "query.limit"
    assert {"field", "message", "code"} <= set(body["errors"][0])


async def test_authentication_is_checked_before_validation(client: AsyncClient) -> None:
    response = await client.get("/courses", params={"limit": 500})  # і без токена, і невалідний
    assert_problem(response, 401, "unauthorized")


async def test_openapi_documents_problem_responses(client: AsyncClient) -> None:
    schema = (await client.get("/openapi.json")).json()
    assert "ProblemDetails" in schema["components"]["schemas"]
    upload = schema["paths"]["/lessons/{lesson_id}/material"]["post"]
    assert {"401", "403", "404", "413", "415", "422"} <= set(upload["responses"])
    assert upload["operationId"] == "upload_lesson_material"
