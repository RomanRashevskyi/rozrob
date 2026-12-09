"""Аудит Mass Assignment.

Правила проєкту:
1. Усі схеми ВХІДНИХ даних успадковують StrictSchema (extra="forbid"): невідоме поле -> 422.
2. Для кожної схеми зафіксовано дозволений набір полів. Додати поле можна лише свідомо:
   тест впаде, і розробник має оновити ALLOWED_INPUT_FIELDS (тобто переглянути безпеку).
3. Службові поля (id, role, hashed_password, created_at, teacher_id, ...) не приймаються
   від клієнта ніколи, окрім `role` у RoleUpdate (лише для admin).
4. Схеми ВІДПОВІДЕЙ не містять секретних полів.
"""

import importlib
import inspect
import pkgutil

import pytest
import pytest_asyncio
from pydantic import BaseModel
from sqlalchemy import select

import app.schemas as schemas_package
from app.models import User
from app.schemas.common import PatchSchema, StrictSchema
from tests.helpers import assert_problem, create_course, create_lesson

ALLOWED_INPUT_FIELDS: dict[str, set[str]] = {
    "RegisterRequest": {"email", "password", "full_name"},
    "LoginRequest": {"email", "password"},
    "RefreshRequest": {"refresh_token"},
    "CourseCreate": {"title", "description", "is_published"},
    "CourseUpdate": {"title", "description", "is_published"},
    "LessonCreate": {"title", "content", "order_index"},
    "LessonUpdate": {"title", "content", "order_index"},
    "EnrollmentCreate": {"course_id"},
    "RoleUpdate": {"role"},
    "ExternalVideoRequest": {"url"},
}

SECRET_OUTPUT_FIELDS = {
    "hashed_password",
    "oauth_id",
    "oauth_provider",
    "jti",
    "family_id",
    "password",
}


def all_schema_models() -> list[type[BaseModel]]:
    models: list[type[BaseModel]] = []
    for module_info in pkgutil.iter_modules(schemas_package.__path__):
        module = importlib.import_module(f"app.schemas.{module_info.name}")
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if issubclass(obj, BaseModel) and obj.__module__ == module.__name__:
                models.append(obj)
    return models


def input_models() -> list[type[BaseModel]]:
    return [
        model
        for model in all_schema_models()
        if issubclass(model, StrictSchema) and model not in (StrictSchema, PatchSchema)
    ]


# --- статичний аудит схем ---


def test_input_schemas_match_the_audited_allow_list() -> None:
    actual = {model.__name__: set(model.model_fields) for model in input_models()}
    assert actual == ALLOWED_INPUT_FIELDS, (
        "Input schemas changed. Review every new field for Mass Assignment risk "
        "and update ALLOWED_INPUT_FIELDS consciously."
    )


def test_every_input_schema_forbids_extra_fields() -> None:
    for model in input_models():
        assert model.model_config.get("extra") == "forbid", model.__name__


def test_response_schemas_never_expose_secrets() -> None:
    inputs = set(input_models())
    for model in all_schema_models():
        if model in inputs:
            continue
        leaked = SECRET_OUTPUT_FIELDS & set(model.model_fields)
        assert not leaked, f"{model.__name__} exposes {sorted(leaked)}"


def test_patch_schemas_do_not_allow_changing_ownership() -> None:
    forbidden = {"id", "teacher_id", "student_id", "course_id", "created_at", "role"}
    for name in ("CourseUpdate", "LessonUpdate"):
        assert not (forbidden & ALLOWED_INPUT_FIELDS[name]), name


async def test_openapi_request_bodies_forbid_unknown_properties(client) -> None:
    schema = (await client.get("/openapi.json")).json()
    components = schema["components"]["schemas"]
    checked = 0
    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            body = operation.get("requestBody", {}).get("content", {}).get("application/json")
            if body is None:
                continue  # multipart (файли) перевіряється окремо
            name = body["schema"]["$ref"].rsplit("/", 1)[-1]
            component = components[name]
            where = f"{method.upper()} {path} ({name})"
            assert component.get("additionalProperties") is False, f"{where} accepts unknown fields"
            assert set(component["properties"]) == ALLOWED_INPUT_FIELDS[name], where
            checked += 1
    assert checked >= 11  # register, login, refresh, logout, курси, уроки, запис, роль, відео


# --- динамічний аудит: спроба підставити службові поля ---


@pytest_asyncio.fixture
async def scenario(client, auth, users):
    course = await create_course(client, auth["teacher"])
    lesson = await create_lesson(client, auth["teacher"], course["id"], title="Original")
    return {"course": course["id"], "lesson": lesson["id"], "student2": users["student2"]}


REGISTER_BODY = {"email": "mass@test.dev", "password": "Passw0rd!x", "full_name": "Mass"}

# (опис, метод, шлях, коректне тіло, актор, службові поля, які намагаємось підставити)
CASES = [
    (
        "register",
        "POST",
        "/auth/register",
        REGISTER_BODY,
        None,
        ["role", "id", "hashed_password", "oauth_provider", "oauth_id", "is_admin", "created_at"],
    ),
    ("login", "POST", "/auth/login", {"email": "a@test.dev", "password": "x"}, None, ["role"]),
    ("refresh", "POST", "/auth/refresh", {"refresh_token": "x"}, None, ["user_id", "role"]),
    ("logout", "POST", "/auth/logout", {"refresh_token": "x"}, None, ["user_id"]),
    (
        "create course",
        "POST",
        "/courses",
        {"title": "T"},
        "teacher",
        ["teacher_id", "id", "created_at", "lessons", "teacher"],
    ),
    (
        "update course",
        "PATCH",
        "/courses/{course}",
        {"title": "T"},
        "teacher",
        ["teacher_id", "id", "created_at"],
    ),
    (
        "create lesson",
        "POST",
        "/courses/{course}/lessons",
        {"title": "T"},
        "teacher",
        ["course_id", "id", "material_url", "external_video_metadata", "created_at"],
    ),
    (
        "update lesson",
        "PATCH",
        "/lessons/{lesson}",
        {"title": "T"},
        "teacher",
        ["course_id", "id", "material_url", "external_video_metadata"],
    ),
    (
        "enroll",
        "POST",
        "/enrollments",
        {"course_id": "{course}"},
        "student",
        ["student_id", "id", "enrolled_at"],
    ),
    (
        "change role",
        "PATCH",
        "/users/{student2}/role",
        {"role": "teacher"},
        "admin",
        ["email", "hashed_password", "id", "oauth_id", "full_name"],
    ),
    (
        "attach video",
        "PUT",
        "/lessons/{lesson}/external-video",
        {"url": "https://youtu.be/abc"},
        "teacher",
        ["status", "metadata", "external_video_metadata"],
    ),
]


@pytest.mark.parametrize(
    ("label", "method", "path", "body", "actor", "extras"),
    CASES,
    ids=[case[0] for case in CASES],
)
async def test_injected_internal_fields_are_rejected(
    label, method, path, body, actor, extras, client, auth, scenario, session_factory
) -> None:
    ids = {key: str(value) for key, value in scenario.items()}
    url = path.format(**ids)
    base = {
        k: (int(v.format(**ids)) if isinstance(v, str) and v.startswith("{") else v)
        for k, v in body.items()
    }
    headers = auth[actor] if actor else {}

    for field in extras:
        payload = {**base, field: "injected"}
        response = await client.request(method, url, json=payload, headers=headers)
        problem = assert_problem(response, 422, "validation-error")
        assert any(e["field"] == f"body.{field}" for e in problem["errors"]), (
            f"{label}: field '{field}' was not rejected"
        )

    # жодних побічних ефектів: реєстрація не створила користувача, урок не змінився
    async with session_factory() as session:
        assert await session.scalar(select(User).where(User.email == "mass@test.dev")) is None
    lesson = await client.get(f"/lessons/{scenario['lesson']}", headers=auth["teacher"])
    assert lesson.json()["title"] == "Original"
    assert lesson.json()["course_id"] == scenario["course"]
    assert lesson.json()["material_url"] is None


async def test_registration_with_extra_privileged_fields_never_creates_an_admin(
    client, session_factory
) -> None:
    response = await client.post("/auth/register", json={**REGISTER_BODY, "role": "admin"})
    assert response.status_code == 422

    clean = await client.post("/auth/register", json=REGISTER_BODY)
    assert clean.status_code == 201
    assert clean.json()["role"] == "student"
