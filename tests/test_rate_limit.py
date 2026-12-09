import pytest
from httpx import AsyncClient

from app.api.deps import get_rate_limiter
from app.core.config import settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.main import app
from tests.helpers import STRONG_PASSWORD, assert_problem, register_user


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


# --- алгоритм ---


def test_allows_up_to_the_limit_then_blocks() -> None:
    limiter = SlidingWindowRateLimiter(time_func=Clock())
    assert all(limiter.hit("k", 3, 60).allowed for _ in range(3))
    blocked = limiter.hit("k", 3, 60)
    assert blocked.allowed is False
    assert blocked.retry_after == pytest.approx(60)


def test_window_slides_and_access_is_restored() -> None:
    clock = Clock()
    limiter = SlidingWindowRateLimiter(time_func=clock)
    limiter.hit("k", 2, 60)
    clock.now += 30
    limiter.hit("k", 2, 60)
    assert limiter.hit("k", 2, 60).allowed is False

    clock.now += 30.1  # перша подія вийшла з вікна
    assert limiter.hit("k", 2, 60).allowed is True


def test_blocked_attempts_do_not_extend_the_block() -> None:
    clock = Clock()
    limiter = SlidingWindowRateLimiter(time_func=clock)
    limiter.hit("k", 1, 60)
    for _ in range(10):
        clock.now += 1
        assert limiter.hit("k", 1, 60).allowed is False
    clock.now += 50  # з моменту єдиної записаної події минуло понад 60 с
    assert limiter.hit("k", 1, 60).allowed is True


def test_keys_are_independent() -> None:
    limiter = SlidingWindowRateLimiter(time_func=Clock())
    assert limiter.hit("a", 1, 60).allowed
    assert limiter.hit("a", 1, 60).allowed is False
    assert limiter.hit("b", 1, 60).allowed


def test_number_of_tracked_keys_is_bounded() -> None:
    clock = Clock()
    limiter = SlidingWindowRateLimiter(max_keys=3, time_func=clock)
    for index in range(10):
        limiter.hit(f"key-{index}", 5, 60)
    assert len(limiter) <= 3


def test_expired_keys_are_evicted_first() -> None:
    clock = Clock()
    limiter = SlidingWindowRateLimiter(max_keys=2, time_func=clock)
    limiter.hit("old", 5, 10)
    clock.now += 11
    limiter.hit("fresh", 5, 60)
    limiter.hit("new", 5, 60)
    assert limiter.hit("fresh", 1, 60).allowed is False  # «fresh» зберігся (1 подія, ліміт 1)


# --- інтеграція ---


@pytest.fixture
def limiter(monkeypatch: pytest.MonkeyPatch):
    instance = SlidingWindowRateLimiter(max_keys=1000)
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_auth_requests", 3)
    monkeypatch.setattr(settings, "rate_limit_login_attempts", 100)
    monkeypatch.setattr(settings, "rate_limit_window_seconds", 60)
    monkeypatch.setattr(settings, "trusted_proxy_count", 0)
    app.dependency_overrides[get_rate_limiter] = lambda: instance
    yield instance
    app.dependency_overrides.pop(get_rate_limiter, None)


async def bad_login(client: AsyncClient, email: str = "nobody@test.dev", **kwargs):
    return await client.post(
        "/auth/login", json={"email": email, "password": "Wr0ng-password"}, **kwargs
    )


async def test_auth_endpoints_are_limited_per_ip(client: AsyncClient, limiter) -> None:
    for _ in range(3):
        assert_problem(await bad_login(client), 401, "unauthorized")

    blocked = await bad_login(client)
    body = assert_problem(blocked, 429, "rate-limited")
    assert int(blocked.headers["retry-after"]) >= 1
    assert "try again" in body["detail"].lower()


async def test_limit_is_shared_between_auth_endpoints(client: AsyncClient, limiter) -> None:
    await bad_login(client)
    await client.post("/auth/refresh", json={"refresh_token": "x"})
    await client.post("/auth/logout", json={"refresh_token": "x"})
    assert_problem(await bad_login(client), 429, "rate-limited")


async def test_rate_limit_is_checked_before_validation(client: AsyncClient, limiter) -> None:
    for _ in range(3):
        await bad_login(client)
    invalid_body = await client.post("/auth/login", json={"email": "not-an-email"})
    assert_problem(invalid_body, 429, "rate-limited")  # а не 422


async def test_me_and_other_endpoints_are_not_limited(client: AsyncClient, limiter) -> None:
    for _ in range(10):
        assert (await client.get("/auth/me")).status_code == 401
        assert (await client.get("/health")).status_code == 200


async def test_login_attempts_are_limited_per_account(
    client: AsyncClient, limiter, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "rate_limit_auth_requests", 1000)
    monkeypatch.setattr(settings, "rate_limit_login_attempts", 2)
    await register_user(client, email="victim@test.dev")

    for _ in range(2):
        assert_problem(await bad_login(client, "victim@test.dev"), 401, "unauthorized")

    # навіть правильний пароль після перевищення ліміту не приймається
    correct = await client.post(
        "/auth/login", json={"email": "victim@test.dev", "password": STRONG_PASSWORD}
    )
    assert_problem(correct, 429, "rate-limited")

    # інші акаунти з тієї ж IP не заблоковані
    assert_problem(await bad_login(client, "someone-else@test.dev"), 401, "unauthorized")


async def test_account_key_is_case_insensitive(
    client: AsyncClient, limiter, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "rate_limit_auth_requests", 1000)
    monkeypatch.setattr(settings, "rate_limit_login_attempts", 2)
    await bad_login(client, "Victim@Test.dev")
    await bad_login(client, "victim@test.dev")
    assert_problem(await bad_login(client, "VICTIM@TEST.DEV"), 429, "rate-limited")


async def test_forwarded_header_is_ignored_without_trusted_proxy(
    client: AsyncClient, limiter
) -> None:
    """Підроблений X-Forwarded-For не дозволяє обійти ліміт."""
    for index in range(3):
        response = await bad_login(client, headers={"X-Forwarded-For": f"10.0.0.{index}"})
        assert response.status_code == 401
    blocked = await bad_login(client, headers={"X-Forwarded-For": "10.0.0.99"})
    assert_problem(blocked, 429, "rate-limited")


async def test_forwarded_header_is_used_behind_a_trusted_proxy(
    client: AsyncClient, limiter, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "trusted_proxy_count", 1)
    # різні клієнти (за версією проксі) мають окремі лічильники
    for index in range(6):
        response = await bad_login(client, headers={"X-Forwarded-For": f"203.0.113.{index}"})
        assert response.status_code == 401
    # а той самий клієнт упирається в ліміт; підробка зліва від останнього запису не діє
    for _ in range(3):
        await bad_login(client, headers={"X-Forwarded-For": "1.1.1.1, 198.51.100.7"})
    blocked = await bad_login(client, headers={"X-Forwarded-For": "2.2.2.2, 198.51.100.7"})
    assert_problem(blocked, 429, "rate-limited")


async def test_oauth_endpoints_share_the_limit(client: AsyncClient, limiter) -> None:
    for _ in range(3):
        await client.get("/auth/oauth/github/login")  # 503/302 — важливо, що запит враховано
    assert_problem(await client.get("/auth/oauth/github/login"), 429, "rate-limited")


async def test_rate_limiting_can_be_turned_off(
    client: AsyncClient, limiter, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    for _ in range(10):
        assert (await bad_login(client)).status_code == 401
