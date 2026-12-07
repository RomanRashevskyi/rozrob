from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from app.core.config import settings
from app.core.security import create_refresh_token
from app.models import RefreshToken, User, UserRole
from tests.helpers import (
    STRONG_PASSWORD,
    assert_problem,
    bearer,
    login_user,
    register_user,
)


def forge(secret: str, *, algorithm: str = "HS256", **overrides) -> str:
    now = datetime.now(UTC)
    claims = {
        "iss": settings.jwt_issuer,
        "sub": "1",
        "sid": "forged-session",
        "type": "access",
        "jti": "forged-jti",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    return jwt.encode(claims | overrides, secret, algorithm=algorithm)


# --- реєстрація ---


async def test_register_creates_student_with_argon2_hash(client: AsyncClient, session_factory):
    response = await client.post(
        "/auth/register",
        json={
            "email": "New.User@Test.dev",
            "password": STRONG_PASSWORD,
            "full_name": "  New User  ",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new.user@test.dev"
    assert body["full_name"] == "New User"
    assert body["role"] == "student"
    assert "password" not in body
    assert "hashed_password" not in body

    async with session_factory() as session:
        stored = await session.scalar(
            select(User.hashed_password).where(User.email == "new.user@test.dev")
        )
    assert stored.startswith("$argon2id$")
    assert STRONG_PASSWORD not in stored


async def test_register_duplicate_email_conflicts_case_insensitively(client: AsyncClient):
    await register_user(client, email="dup@test.dev")
    response = await client.post(
        "/auth/register",
        json={"email": "DUP@test.dev", "password": STRONG_PASSWORD, "full_name": "Other"},
    )
    assert_problem(response, 409, "conflict")


@pytest.mark.parametrize("password", ["short1A", "onlyletterslong", "1234567890123"])
async def test_register_rejects_weak_passwords(client: AsyncClient, password: str):
    response = await client.post(
        "/auth/register", json={"email": "weak@test.dev", "password": password, "full_name": "W"}
    )
    body = assert_problem(response, 422, "validation-error")
    assert body["errors"][0]["field"] == "body.password"


async def test_register_rejects_role_field(client: AsyncClient):
    """Mass Assignment: роль не можна передати при реєстрації."""
    response = await client.post(
        "/auth/register",
        json={
            "email": "evil@test.dev",
            "password": STRONG_PASSWORD,
            "full_name": "Evil",
            "role": "admin",
        },
    )
    body = assert_problem(response, 422, "validation-error")
    assert body["errors"][0]["field"] == "body.role"


async def test_register_rejects_invalid_email(client: AsyncClient):
    response = await client.post(
        "/auth/register",
        json={"email": "not-an-email", "password": STRONG_PASSWORD, "full_name": "X"},
    )
    body = assert_problem(response, 422, "validation-error")
    assert body["errors"][0]["field"] == "body.email"


# --- вхід ---


async def test_login_returns_token_pair(client: AsyncClient):
    await register_user(client)
    response = await client.post(
        "/auth/login", json={"email": "USER@test.dev", "password": STRONG_PASSWORD}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == settings.access_token_expire_minutes * 60
    assert body["access_token"] != body["refresh_token"]


async def test_login_failures_are_indistinguishable(client: AsyncClient):
    await register_user(client)
    wrong_password = await client.post(
        "/auth/login", json={"email": "user@test.dev", "password": "Wr0ng-password"}
    )
    unknown_email = await client.post(
        "/auth/login", json={"email": "nobody@test.dev", "password": STRONG_PASSWORD}
    )
    first = assert_problem(wrong_password, 401, "unauthorized")
    second = assert_problem(unknown_email, 401, "unauthorized")
    assert first["detail"] == second["detail"]
    assert wrong_password.headers["www-authenticate"] == "Bearer"


async def test_oauth_only_account_cannot_use_password_login(client: AsyncClient, session_factory):
    async with session_factory() as session:
        session.add(
            User(
                email="oauth@test.dev",
                full_name="OAuth User",
                role=UserRole.STUDENT,
                oauth_provider="github",
                oauth_id="42",
            )
        )
        await session.commit()
    response = await client.post(
        "/auth/login", json={"email": "oauth@test.dev", "password": STRONG_PASSWORD}
    )
    assert_problem(response, 401, "unauthorized")


async def test_login_rejects_unknown_fields(client: AsyncClient):
    response = await client.post(
        "/auth/login",
        json={"email": "user@test.dev", "password": STRONG_PASSWORD, "remember": True},
    )
    assert_problem(response, 422, "validation-error")


# --- захищений маршрут ---


async def test_me_requires_a_valid_access_token(client: AsyncClient):
    await register_user(client)
    tokens = await login_user(client)

    ok = await client.get("/auth/me", headers=bearer(tokens["access_token"]))
    assert ok.status_code == 200
    assert ok.json()["email"] == "user@test.dev"
    assert "hashed_password" not in ok.json()

    assert_problem(await client.get("/auth/me"), 401, "unauthorized")
    assert_problem(
        await client.get("/auth/me", headers={"Authorization": "Basic dXNlcjpwYXNz"}),
        401,
        "unauthorized",
    )
    assert_problem(await client.get("/auth/me", headers=bearer("not.a.jwt")), 401, "unauthorized")
    # refresh-токен не приймається як access
    refresh_as_access = await client.get("/auth/me", headers=bearer(tokens["refresh_token"]))
    assert_problem(refresh_as_access, 401, "unauthorized")


async def test_missing_token_response_has_www_authenticate(client: AsyncClient):
    response = await client.get("/auth/me")
    assert_problem(response, 401, "unauthorized")
    assert response.headers["www-authenticate"] == "Bearer"


async def test_expired_access_token_is_rejected(client: AsyncClient, monkeypatch):
    await register_user(client)
    monkeypatch.setattr(settings, "access_token_expire_minutes", -1)
    tokens = await login_user(client)

    response = await client.get("/auth/me", headers=bearer(tokens["access_token"]))
    body = assert_problem(response, 401, "unauthorized")
    assert "expired" in body["detail"]


async def test_forged_tokens_are_rejected(client: AsyncClient):
    real_secret = settings.jwt_secret_key.get_secret_value()
    forged_tokens = {
        "wrong secret": forge("another-secret-another-secret-another-123"),
        "alg none": forge("", algorithm="none"),
        "wrong issuer": forge(real_secret, iss="someone-else"),
        "expired": forge(real_secret, exp=datetime.now(UTC) - timedelta(hours=1)),
        "unknown user and session": forge(real_secret, sub="987654"),
    }
    for name, token in forged_tokens.items():
        response = await client.get("/auth/me", headers=bearer(token))
        assert response.status_code == 401, name


# --- повний цикл ---


async def test_full_auth_cycle(client: AsyncClient):
    await register_user(client)
    first = await login_user(client)
    assert (await client.get("/auth/me", headers=bearer(first["access_token"]))).status_code == 200

    refreshed = await client.post("/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert refreshed.status_code == 200
    second = refreshed.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert second["access_token"] != first["access_token"]
    assert (await client.get("/auth/me", headers=bearer(second["access_token"]))).status_code == 200

    logout = await client.post("/auth/logout", json={"refresh_token": second["refresh_token"]})
    assert logout.status_code == 204

    # після виходу відхиляється і відкликаний refresh-токен...
    after_logout = await client.post(
        "/auth/refresh", json={"refresh_token": second["refresh_token"]}
    )
    assert_problem(after_logout, 401, "unauthorized")
    # ...і access-токени цієї сесії (навіть із ще чинним строком дії)
    for tokens in (first, second):
        response = await client.get("/auth/me", headers=bearer(tokens["access_token"]))
        body = assert_problem(response, 401, "unauthorized")
        assert "revoked" in body["detail"]


async def test_logout_is_idempotent(client: AsyncClient):
    await register_user(client)
    tokens = await login_user(client)
    payload = {"refresh_token": tokens["refresh_token"]}
    assert (await client.post("/auth/logout", json=payload)).status_code == 204
    assert (await client.post("/auth/logout", json=payload)).status_code == 204


async def test_logout_with_garbage_or_wrong_type_token(client: AsyncClient):
    await register_user(client)
    tokens = await login_user(client)
    garbage = await client.post("/auth/logout", json={"refresh_token": "garbage"})
    assert_problem(garbage, 401, "unauthorized")
    access_instead = await client.post(
        "/auth/logout", json={"refresh_token": tokens["access_token"]}
    )
    assert_problem(access_instead, 401, "unauthorized")


async def test_logout_accepts_expired_refresh_token(client: AsyncClient):
    long_ago = datetime.now(UTC) - timedelta(days=30)
    token = create_refresh_token(
        1, "old-session", "old-jti", now=long_ago, expires_at=long_ago + timedelta(days=7)
    )
    response = await client.post("/auth/logout", json={"refresh_token": token})
    assert response.status_code == 204


async def test_logout_only_ends_its_own_session(client: AsyncClient):
    await register_user(client)
    laptop = await login_user(client)
    phone = await login_user(client)

    await client.post("/auth/logout", json={"refresh_token": laptop["refresh_token"]})

    assert_problem(
        await client.get("/auth/me", headers=bearer(laptop["access_token"])), 401, "unauthorized"
    )
    assert (await client.get("/auth/me", headers=bearer(phone["access_token"]))).status_code == 200


# --- ротація та виявлення повторного використання ---


async def test_reusing_rotated_refresh_token_revokes_whole_session(client: AsyncClient):
    await register_user(client)
    first = await login_user(client)
    second = (
        await client.post("/auth/refresh", json={"refresh_token": first["refresh_token"]})
    ).json()

    # повторне пред'явлення вже використаного токена — ознака викрадення
    replay = await client.post("/auth/refresh", json={"refresh_token": first["refresh_token"]})
    body = assert_problem(replay, 401, "unauthorized")
    assert "revoked" in body["detail"]

    # «законний» новіший токен і його access теж вимкнено
    assert_problem(
        await client.post("/auth/refresh", json={"refresh_token": second["refresh_token"]}),
        401,
        "unauthorized",
    )
    assert_problem(
        await client.get("/auth/me", headers=bearer(second["access_token"])), 401, "unauthorized"
    )


async def test_refresh_tokens_are_tracked_in_database(client: AsyncClient, session_factory):
    await register_user(client)
    first = await login_user(client)
    await client.post("/auth/refresh", json={"refresh_token": first["refresh_token"]})

    async with session_factory() as session:
        rows = (
            (await session.execute(select(RefreshToken).order_by(RefreshToken.id))).scalars().all()
        )
    assert len(rows) == 2
    assert rows[0].revoked_at is not None  # старий відкликано при ротації
    assert rows[1].revoked_at is None
    assert rows[0].family_id == rows[1].family_id  # одна сесія
    assert rows[0].jti != rows[1].jti
    assert first["refresh_token"] not in (rows[0].jti, rows[1].jti)  # сам токен не зберігається


async def test_refresh_rejects_invalid_tokens(client: AsyncClient):
    await register_user(client)
    tokens = await login_user(client)

    garbage = await client.post("/auth/refresh", json={"refresh_token": "garbage"})
    assert_problem(garbage, 401, "unauthorized")

    access_instead = await client.post(
        "/auth/refresh", json={"refresh_token": tokens["access_token"]}
    )
    assert_problem(access_instead, 401, "unauthorized")

    now = datetime.now(UTC)
    unknown = create_refresh_token(
        1, "ghost-session", "ghost-jti", now=now, expires_at=now + timedelta(days=1)
    )
    unknown_response = await client.post("/auth/refresh", json={"refresh_token": unknown})
    assert_problem(unknown_response, 401, "unauthorized")


async def test_refresh_rejects_token_expired_in_database(client: AsyncClient, session_factory):
    await register_user(client)
    tokens = await login_user(client)
    async with session_factory() as session:
        await session.execute(
            update(RefreshToken).values(expires_at=datetime.now(UTC) - timedelta(days=1))
        )
        await session.commit()

    response = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    body = assert_problem(response, 401, "unauthorized")
    assert "expired" in body["detail"]


async def test_openapi_declares_bearer_security_on_protected_routes(client: AsyncClient):
    schema = (await client.get("/openapi.json")).json()
    me = schema["paths"]["/auth/me"]["get"]
    assert me["security"]
    assert "HTTPBearer" in schema["components"]["securitySchemes"]
    assert "security" not in schema["paths"]["/auth/login"]["post"]
