from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import pytest_asyncio
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import func, select

from app.core.config import settings
from app.core.oauth_state import create_state
from app.integrations.github_oauth import GitHubOAuthClient, get_github_client
from app.main import app
from app.models import User
from tests.helpers import assert_problem, bearer, login_user, register_user

LOGIN = "/auth/oauth/github/login"
CALLBACK = "/auth/oauth/github/callback"
LINK = "/auth/oauth/github/link"
REDIRECT_URL = "http://localhost:8000/auth/oauth/github/callback"


class FakeGitHub:
    """Імітація GitHub: сторінка токена та API. `overrides` підміняє відповідь (або кидає
    виняток) для одного з маршрутів: "token", "user", "emails"."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.overrides: dict[str, httpx.Response | Exception] = {}
        self.user: dict = {"id": 12345, "login": "octocat", "name": "The Octocat", "email": None}
        self.emails: list[dict] = [
            {"email": "octocat@users.noreply.github.com", "primary": False, "verified": True},
            {"email": "Octo@Example.com", "primary": True, "verified": True},
        ]

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        route = {
            "/login/oauth/access_token": "token",
            "/user": "user",
            "/user/emails": "emails",
        }.get(request.url.path)

        if route in self.overrides:
            item = self.overrides[route]
            if isinstance(item, Exception):
                raise item
            return item
        if route == "token":
            form = parse_qs(request.content.decode())
            if form.get("code") == ["bad-code"]:
                return httpx.Response(200, json={"error": "bad_verification_code"})
            return httpx.Response(200, json={"access_token": "gho_test", "token_type": "bearer"})
        if route == "user":
            return httpx.Response(200, json=self.user)
        if route == "emails":
            return httpx.Response(200, json=self.emails)
        return httpx.Response(404)


@pytest_asyncio.fixture
async def github(client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    fake = FakeGitHub()
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(fake.handle))
    monkeypatch.setattr(settings, "github_client_id", "test-client-id")
    monkeypatch.setattr(settings, "github_client_secret", SecretStr("test-client-secret"))
    monkeypatch.setattr(settings, "oauth_redirect_url", REDIRECT_URL)
    app.dependency_overrides[get_github_client] = lambda: GitHubOAuthClient(http_client)
    yield fake
    await http_client.aclose()
    app.dependency_overrides.pop(get_github_client, None)


async def start_login(client: AsyncClient) -> str:
    response = await client.get(LOGIN)
    assert response.status_code == 302, response.text
    return parse_qs(urlparse(response.headers["location"]).query)["state"][0]


async def callback(client: AsyncClient, state: str | None, code: str | None = "good-code", **extra):
    params = {"state": state, "code": code, **extra}
    return await client.get(CALLBACK, params={k: v for k, v in params.items() if v is not None})


async def user_by_email(session_factory, email: str) -> User | None:
    async with session_factory() as session:
        return await session.scalar(select(User).where(User.email == email))


# --- початок потоку ---


async def test_login_redirects_to_github_and_sets_state_cookie(client: AsyncClient, github):
    response = await client.get(LOGIN)

    assert response.status_code == 302
    location = urlparse(response.headers["location"])
    assert f"{location.scheme}://{location.netloc}{location.path}" == (
        "https://github.com/login/oauth/authorize"
    )
    query = parse_qs(location.query)
    assert query["client_id"] == ["test-client-id"]
    assert query["redirect_uri"] == [REDIRECT_URL]
    assert "user:email" in query["scope"][0]
    state = query["state"][0]
    assert len(state) > 40

    cookie = response.headers["set-cookie"]
    assert f"oauth_state={state}" in cookie
    assert "httponly" in cookie.lower()
    assert "samesite=lax" in cookie.lower()
    assert "path=/auth/oauth" in cookie.lower()
    assert "max-age=600" in cookie.lower()
    assert github.requests == []  # на цьому кроці до GitHub ніхто не звертається


async def test_each_login_gets_a_fresh_state(client: AsyncClient, github):
    assert await start_login(client) != await start_login(client)


async def test_oauth_returns_503_when_not_configured(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "github_client_id", None)
    monkeypatch.setattr(settings, "github_client_secret", None)
    assert_problem(await client.get(LOGIN), 503, "oauth-not-configured")
    assert_problem(await client.get(CALLBACK, params={"code": "x", "state": "y"}), 503)


# --- успішні потоки ---


async def test_first_login_creates_a_student_account(
    client: AsyncClient, github: FakeGitHub, session_factory
):
    state = await start_login(client)
    response = await callback(client, state)

    assert response.status_code == 200
    tokens = response.json()
    assert tokens["token_type"] == "bearer"
    assert 'oauth_state=""' in response.headers["set-cookie"] or (
        "max-age=0" in response.headers["set-cookie"].lower()
    )  # state одноразовий: cookie видалено

    me = await client.get("/auth/me", headers=bearer(tokens["access_token"]))
    assert me.status_code == 200
    body = me.json()
    assert body["email"] == "octo@example.com"  # primary + verified, нормалізований
    assert body["full_name"] == "The Octocat"
    assert body["role"] == "student"

    user = await user_by_email(session_factory, "octo@example.com")
    assert user is not None
    assert user.hashed_password is None
    assert (user.oauth_provider, user.oauth_id) == ("github", "12345")


async def test_exchange_request_is_server_to_server_and_profile_uses_bearer_token(
    client: AsyncClient, github: FakeGitHub
):
    await callback(client, await start_login(client))

    exchange, profile, emails = github.requests
    assert exchange.method == "POST"
    assert exchange.headers["accept"] == "application/json"
    form = parse_qs(exchange.content.decode())
    assert form["client_id"] == ["test-client-id"]
    assert form["client_secret"] == ["test-client-secret"]
    assert form["code"] == ["good-code"]
    assert form["redirect_uri"] == [REDIRECT_URL]
    assert profile.headers["authorization"] == "Bearer gho_test"
    assert emails.headers["authorization"] == "Bearer gho_test"


async def test_second_login_reuses_the_same_account(
    client: AsyncClient, github: FakeGitHub, session_factory
):
    first = (await callback(client, await start_login(client))).json()
    second = (await callback(client, await start_login(client))).json()

    ids = []
    for tokens in (first, second):
        me = await client.get("/auth/me", headers=bearer(tokens["access_token"]))
        ids.append(me.json()["id"])
    assert ids[0] == ids[1]

    async with session_factory() as session:
        count = await session.scalar(select(func.count()).select_from(User))
    assert count == 1


async def test_name_falls_back_to_login(client: AsyncClient, github: FakeGitHub):
    github.user = {"id": 777, "login": "nameless", "name": None}
    tokens = (await callback(client, await start_login(client))).json()
    me = await client.get("/auth/me", headers=bearer(tokens["access_token"]))
    assert me.json()["full_name"] == "nameless"


async def test_oauth_account_cannot_log_in_with_a_password(client: AsyncClient, github: FakeGitHub):
    await callback(client, await start_login(client))
    response = await client.post(
        "/auth/login", json={"email": "octo@example.com", "password": "Passw0rd!x"}
    )
    assert_problem(response, 401, "unauthorized")


# --- захист від CSRF (state) ---


async def test_callback_without_state_cookie_is_rejected(client: AsyncClient, github: FakeGitHub):
    state = await start_login(client)
    client.cookies.clear()  # браузер, який потоку не починав
    response = await callback(client, state)
    assert_problem(response, 400, "oauth-error")
    assert github.requests == []  # без state до GitHub навіть не звертаємось


async def test_callback_with_state_from_another_flow_is_rejected(
    client: AsyncClient, github: FakeGitHub
):
    await start_login(client)  # cookie цього браузера = state №1
    attacker_state = create_state()  # цілком валідний, але інший
    response = await callback(client, attacker_state)
    assert_problem(response, 400, "oauth-error")
    assert github.requests == []


async def test_callback_without_state_is_rejected(client: AsyncClient, github: FakeGitHub):
    await start_login(client)
    assert_problem(await callback(client, None), 400, "oauth-error")


async def test_forged_state_is_rejected(client: AsyncClient, github: FakeGitHub):
    client.cookies.clear()
    response = await client.get(
        CALLBACK,
        params={"code": "good-code", "state": "forged"},
        headers={"Cookie": "oauth_state=forged"},
    )
    assert_problem(response, 400, "oauth-error")
    assert github.requests == []


async def test_expired_state_is_rejected(client: AsyncClient, github: FakeGitHub):
    state = create_state(now=datetime.now(UTC) - timedelta(hours=1))  # строк дії вже минув
    client.cookies.clear()
    response = await client.get(
        CALLBACK,
        params={"code": "good-code", "state": state},
        headers={"Cookie": f"oauth_state={state}"},
    )
    body = assert_problem(response, 400, "oauth-error")
    assert "expired" in body["detail"]
    assert github.requests == []


# --- помилки провайдера ---


async def test_user_denied_access(client: AsyncClient, github: FakeGitHub):
    state = await start_login(client)
    response = await callback(client, state, code=None, error="access_denied")
    body = assert_problem(response, 400, "oauth-error")
    assert "access_denied" in body["detail"]
    assert github.requests == []


async def test_error_description_is_not_echoed(client: AsyncClient, github: FakeGitHub):
    state = await start_login(client)
    response = await callback(client, state, code=None, error="<script>alert(1)</script>")
    body = assert_problem(response, 400, "oauth-error")
    assert "<script>" not in body["detail"]


async def test_missing_code(client: AsyncClient, github: FakeGitHub):
    state = await start_login(client)
    assert_problem(await callback(client, state, code=None), 400, "oauth-error")


async def test_bad_authorization_code(client: AsyncClient, github: FakeGitHub):
    state = await start_login(client)
    response = await callback(client, state, code="bad-code")
    body = assert_problem(response, 400, "oauth-error")
    assert "rejected" in body["detail"]


async def test_github_outage_maps_to_502(client: AsyncClient, github: FakeGitHub):
    github.overrides["token"] = httpx.Response(503)
    response = await callback(client, await start_login(client))
    assert_problem(response, 502, "external-service-error")


async def test_github_timeout_maps_to_504(client: AsyncClient, github: FakeGitHub):
    github.overrides["token"] = httpx.ReadTimeout("slow")
    response = await callback(client, await start_login(client))
    assert_problem(response, 504, "external-service-timeout")


async def test_rejected_access_token(client: AsyncClient, github: FakeGitHub):
    github.overrides["user"] = httpx.Response(401)
    response = await callback(client, await start_login(client))
    assert_problem(response, 400, "oauth-error")


async def test_account_without_verified_email_is_not_created(
    client: AsyncClient, github: FakeGitHub, session_factory
):
    github.emails = [{"email": "unverified@example.com", "primary": True, "verified": False}]
    response = await callback(client, await start_login(client))
    body = assert_problem(response, 400, "oauth-error")
    assert "verified email" in body["detail"]
    assert await user_by_email(session_factory, "unverified@example.com") is None


# --- політика ідентичності ---


async def test_email_of_a_local_account_is_not_auto_linked(
    client: AsyncClient, github: FakeGitHub, session_factory
):
    """Захист від pre-hijacking: збіг email не дає права увійти в чужий акаунт."""
    await register_user(client, email="octo@example.com")

    response = await callback(client, await start_login(client))
    assert_problem(response, 409, "conflict")

    local = await user_by_email(session_factory, "octo@example.com")
    assert local is not None
    assert local.oauth_provider is None  # акаунт не змінено
    assert local.hashed_password is not None


# --- явна прив'язка ---


async def test_link_requires_authentication(client: AsyncClient, github: FakeGitHub):
    assert_problem(await client.post(LINK), 401, "unauthorized")


async def test_link_github_to_existing_account(
    client: AsyncClient, github: FakeGitHub, session_factory
):
    registered = await register_user(client, email="local@test.dev")
    tokens = await login_user(client, email="local@test.dev")

    started = await client.post(LINK, headers=bearer(tokens["access_token"]))
    assert started.status_code == 200
    authorization_url = started.json()["authorization_url"]
    assert authorization_url.startswith("https://github.com/login/oauth/authorize?")
    assert "oauth_state=" in started.headers["set-cookie"]

    state = parse_qs(urlparse(authorization_url).query)["state"][0]
    linked = await callback(client, state)
    assert linked.status_code == 200

    user = await user_by_email(session_factory, "local@test.dev")  # email не змінився
    assert user is not None
    assert (user.oauth_provider, user.oauth_id) == ("github", "12345")
    assert user.hashed_password is not None  # вхід за паролем залишається

    # тепер вхід через GitHub веде в цей самий акаунт
    again = (await callback(client, await start_login(client))).json()
    me = await client.get("/auth/me", headers=bearer(again["access_token"]))
    assert me.json()["id"] == registered["id"]


async def test_link_state_cannot_be_replayed_in_another_browser(
    client: AsyncClient, github: FakeGitHub
):
    await register_user(client, email="local@test.dev")
    tokens = await login_user(client, email="local@test.dev")
    started = await client.post(LINK, headers=bearer(tokens["access_token"]))
    state = parse_qs(urlparse(started.json()["authorization_url"]).query)["state"][0]

    client.cookies.clear()  # інший браузер без cookie
    assert_problem(await callback(client, state), 400, "oauth-error")


async def test_cannot_link_a_github_account_already_used_by_someone_else(
    client: AsyncClient, github: FakeGitHub
):
    await callback(client, await start_login(client))  # GitHub 12345 -> перший користувач

    await register_user(client, email="other@test.dev")
    tokens = await login_user(client, email="other@test.dev")
    started = await client.post(LINK, headers=bearer(tokens["access_token"]))
    state = parse_qs(urlparse(started.json()["authorization_url"]).query)["state"][0]

    assert_problem(await callback(client, state), 409, "conflict")


async def test_cannot_link_twice(client: AsyncClient, github: FakeGitHub):
    await register_user(client, email="local@test.dev")
    tokens = await login_user(client, email="local@test.dev")
    headers = bearer(tokens["access_token"])

    for expected in (200, 409):
        started = await client.post(LINK, headers=headers)
        state = parse_qs(urlparse(started.json()["authorization_url"]).query)["state"][0]
        response = await callback(client, state)
        assert response.status_code == expected, response.text
