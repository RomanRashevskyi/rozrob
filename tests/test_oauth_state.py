from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import settings
from app.core.exceptions import OAuthError, UnauthorizedError
from app.core.oauth_state import create_state, verify_state
from app.core.security import TokenType, create_access_token, decode_token


def test_state_roundtrip() -> None:
    state = create_state()
    assert verify_state(state, state).link_user_id is None


def test_state_carries_the_account_to_link() -> None:
    state = create_state(link_user_id=42)
    assert verify_state(state, state).link_user_id == 42


def test_states_are_unique() -> None:
    assert create_state() != create_state()


@pytest.mark.parametrize(("state", "cookie"), [(None, "x"), ("x", None), ("", ""), (None, None)])
def test_missing_state_or_cookie_is_rejected(state, cookie) -> None:
    with pytest.raises(OAuthError, match="Invalid or missing"):
        verify_state(state, cookie)


def test_state_must_match_the_cookie() -> None:
    with pytest.raises(OAuthError, match="Invalid or missing"):
        verify_state(create_state(), create_state())  # обидва валідні, але не однакові


def test_tampered_state_is_rejected_even_if_cookie_matches() -> None:
    state = create_state()
    tampered = state[:-3] + ("abc" if not state.endswith("abc") else "xyz")
    with pytest.raises(OAuthError, match="Invalid or missing"):
        verify_state(tampered, tampered)


def test_non_ascii_values_do_not_crash_the_comparison() -> None:
    with pytest.raises(OAuthError):
        verify_state("стан", "стан")


def test_expired_state_is_rejected() -> None:
    long_ago = datetime.now(UTC) - timedelta(hours=1)
    state = create_state(now=long_ago)  # exp = long_ago + TTL, тобто вже в минулому
    with pytest.raises(OAuthError, match="expired"):
        verify_state(state, state)


def test_access_token_cannot_be_used_as_state() -> None:
    token = create_access_token(1, "session")
    with pytest.raises(OAuthError):
        verify_state(token, token)


def test_state_cannot_be_used_as_access_or_refresh_token() -> None:
    state = create_state(link_user_id=1)
    for token_type in (TokenType.ACCESS, TokenType.REFRESH):
        with pytest.raises(UnauthorizedError):
            decode_token(state, token_type)


def test_state_ttl_comes_from_settings() -> None:
    state = create_state()
    claims = jwt.decode(
        state,
        settings.jwt_secret_key.get_secret_value(),
        algorithms=["HS256"],
        issuer=settings.jwt_issuer,
    )
    assert claims["exp"] - claims["iat"] == settings.oauth_state_ttl_seconds
