"""Хешування паролів (Argon2id) та JWT (access / refresh)."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import settings
from app.core.exceptions import UnauthorizedError

# ---------------------------------------------------------------------------
# Паролі
# ---------------------------------------------------------------------------

_hasher = PasswordHasher(
    time_cost=settings.argon2_time_cost,
    memory_cost=settings.argon2_memory_cost_kib,
    parallelism=settings.argon2_parallelism,
)

# Хеш-«пустушка»: якщо користувача немає, перевірка все одно виконується, тож час відповіді
# не показує, чи існує такий email (захист від перебору облікових записів).
_DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    """Argon2id із випадковою сіллю; параметри входять у сам хеш."""
    return _hasher.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    """Стійка до тайминг-атак перевірка. Для hashed=None перевіряє «пустушку» і дає False."""
    try:
        _hasher.verify(hashed or _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return hashed is not None


def password_needs_rehash(hashed: str) -> bool:
    """True, якщо хеш створено зі слабшими параметрами, ніж поточні налаштування."""
    try:
        return _hasher.check_needs_rehash(hashed)
    except InvalidHashError:
        return False


# ---------------------------------------------------------------------------
# JWT
# ---------------------------------------------------------------------------


class TokenType(StrEnum):
    ACCESS = "access"
    REFRESH = "refresh"


REQUIRED_CLAIMS = ["exp", "iat", "iss", "sub", "jti", "sid", "type"]


@dataclass(frozen=True)
class TokenPayload:
    user_id: int
    session_id: str
    jti: str
    type: TokenType
    expires_at: datetime


def _encode(claims: dict) -> str:
    return jwt.encode(
        claims, settings.jwt_secret_key.get_secret_value(), algorithm=settings.jwt_algorithm
    )


def _base_claims(user_id: int, session_id: str, token_type: TokenType, jti: str, now: datetime):
    return {
        "iss": settings.jwt_issuer,
        "sub": str(user_id),  # за RFC 7519 sub — рядок
        "sid": session_id,  # ідентифікатор сесії (родини refresh-токенів)
        "type": token_type.value,
        "jti": jti,
        "iat": now,
    }


def create_access_token(user_id: int, session_id: str, *, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    claims = _base_claims(user_id, session_id, TokenType.ACCESS, uuid.uuid4().hex, now)
    claims["exp"] = now + timedelta(minutes=settings.access_token_expire_minutes)
    return _encode(claims)


def create_refresh_token(
    user_id: int, session_id: str, jti: str, *, now: datetime, expires_at: datetime
) -> str:
    claims = _base_claims(user_id, session_id, TokenType.REFRESH, jti, now)
    claims["exp"] = expires_at
    return _encode(claims)


def decode_token(token: str, expected_type: TokenType, *, verify_exp: bool = True) -> TokenPayload:
    """Перевіряє підпис, алгоритм (зафіксований), видавця, обов'язкові claims і тип токена.
    Будь-яка проблема -> 401 із загальним повідомленням (деталі не розкриваємо)."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],  # лише очікуваний алгоритм (проти alg=none)
            issuer=settings.jwt_issuer,
            options={"require": REQUIRED_CLAIMS, "verify_exp": verify_exp},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Token has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("Invalid token") from exc

    if claims["type"] != expected_type.value:
        raise UnauthorizedError("Invalid token type")
    try:
        user_id = int(claims["sub"])
    except (TypeError, ValueError) as exc:
        raise UnauthorizedError("Invalid token") from exc

    return TokenPayload(
        user_id=user_id,
        session_id=str(claims["sid"]),
        jti=str(claims["jti"]),
        type=expected_type,
        expires_at=datetime.fromtimestamp(claims["exp"], UTC),
    )
