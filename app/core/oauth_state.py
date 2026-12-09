"""Параметр `state` для OAuth2: захист від CSRF під час входу через зовнішнього провайдера.

`state` — підписаний JWT (одноразовий випадковий jti, строк дії, опційно id користувача для
прив'язки акаунта). Він передається провайдеру в URL і ЩЕ раз зберігається в HttpOnly-cookie
браузера, який почав вхід. На callback обидва значення мають збігтися та мати чинний підпис.
Тому зловмисник не може підсунути жертві свій код авторизації: у браузера жертви немає cookie.
"""

import hmac
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import settings
from app.core.exceptions import OAuthError

STATE_TYPE = "oauth_state"
STATE_COOKIE_NAME = "oauth_state"
STATE_COOKIE_PATH = "/auth/oauth"  # cookie надсилається лише на ендпоінти OAuth


@dataclass(frozen=True)
class OAuthState:
    link_user_id: int | None  # заповнено, якщо потік запущено для прив'язки до акаунта


def create_state(*, link_user_id: int | None = None, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    claims: dict = {
        "iss": settings.jwt_issuer,
        "type": STATE_TYPE,  # access/refresh-токени за цим типом не приймаються й навпаки
        "jti": uuid.uuid4().hex,
        "iat": now,
        "exp": now + timedelta(seconds=settings.oauth_state_ttl_seconds),
    }
    if link_user_id is not None:
        claims["uid"] = link_user_id
    return jwt.encode(
        claims, settings.jwt_secret_key.get_secret_value(), algorithm=settings.jwt_algorithm
    )


def verify_state(state: str | None, cookie_state: str | None) -> OAuthState:
    """Кидає OAuthError, якщо state відсутній, не збігається з cookie, підроблений чи
    прострочений."""
    if not state or not cookie_state:
        raise OAuthError("Invalid or missing OAuth state")
    # порівняння за сталий час (без витоку інформації про збіг по символах)
    if not hmac.compare_digest(state.encode(), cookie_state.encode()):
        raise OAuthError("Invalid or missing OAuth state")

    try:
        claims = jwt.decode(
            state,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "iss", "jti", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise OAuthError("OAuth state has expired, please start again") from exc
    except jwt.InvalidTokenError as exc:
        raise OAuthError("Invalid or missing OAuth state") from exc

    if claims["type"] != STATE_TYPE:
        raise OAuthError("Invalid or missing OAuth state")

    link_user_id = claims.get("uid")
    if link_user_id is not None and not isinstance(link_user_id, int):
        raise OAuthError("Invalid or missing OAuth state")
    return OAuthState(link_user_id=link_user_id)
