from datetime import UTC, datetime, timedelta

import jwt
import pytest
from argon2 import PasswordHasher

from app.core.config import settings
from app.core.exceptions import UnauthorizedError
from app.core.security import (
    TokenType,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    password_needs_rehash,
    verify_password,
)


def test_password_hash_is_argon2id_and_verifies() -> None:
    hashed = hash_password("Passw0rd!")
    assert hashed.startswith("$argon2id$")
    assert "Passw0rd!" not in hashed
    assert verify_password("Passw0rd!", hashed) is True
    assert verify_password("passw0rd!", hashed) is False


def test_hashes_are_salted() -> None:
    assert hash_password("Passw0rd!") != hash_password("Passw0rd!")


def test_verify_without_stored_hash_is_always_false() -> None:
    assert verify_password("anything", None) is False
    assert verify_password("not-a-real-password", None) is False


def test_verify_rejects_garbage_hash() -> None:
    assert verify_password("x", "not-an-argon2-hash") is False


def test_needs_rehash_detects_weaker_parameters() -> None:
    assert password_needs_rehash(hash_password("Passw0rd!")) is False
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash("Passw0rd!")
    assert password_needs_rehash(weak) is True


def test_access_token_roundtrip() -> None:
    token = create_access_token(42, "session-1")
    payload = decode_token(token, TokenType.ACCESS)
    assert payload.user_id == 42
    assert payload.session_id == "session-1"
    assert payload.type is TokenType.ACCESS
    assert payload.expires_at > datetime.now(UTC)


def test_refresh_token_roundtrip() -> None:
    now = datetime.now(UTC)
    token = create_refresh_token(7, "sid", "jti-1", now=now, expires_at=now + timedelta(days=1))
    payload = decode_token(token, TokenType.REFRESH)
    assert (payload.user_id, payload.session_id, payload.jti) == (7, "sid", "jti-1")


def test_token_type_is_enforced() -> None:
    access = create_access_token(1, "sid")
    with pytest.raises(UnauthorizedError, match="type"):
        decode_token(access, TokenType.REFRESH)


def test_garbage_and_tampered_tokens_are_rejected() -> None:
    with pytest.raises(UnauthorizedError):
        decode_token("not.a.jwt", TokenType.ACCESS)

    token = create_access_token(1, "sid")
    header, body, signature = token.split(".")
    tampered = f"{header}.{body}.{signature[:-3]}abc"
    with pytest.raises(UnauthorizedError):
        decode_token(tampered, TokenType.ACCESS)


def test_token_signed_with_other_key_is_rejected() -> None:
    now = datetime.now(UTC)
    claims = {
        "iss": settings.jwt_issuer,
        "sub": "1",
        "sid": "s",
        "type": "access",
        "jti": "j",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    forged = jwt.encode(claims, "another-secret-another-secret-another-1", algorithm="HS256")
    with pytest.raises(UnauthorizedError):
        decode_token(forged, TokenType.ACCESS)


def test_expired_token_has_specific_message() -> None:
    now = datetime.now(UTC) - timedelta(hours=1)
    token = create_access_token(1, "sid", now=now)  # exp = now + 15 хв, тобто вже в минулому
    with pytest.raises(UnauthorizedError, match="expired"):
        decode_token(token, TokenType.ACCESS)
