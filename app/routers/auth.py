from fastapi import APIRouter, Depends, Request, Response, status

from app.api.deps import (
    AuthServiceDep,
    CurrentUserDep,
    RateLimiterDep,
    enforce_auth_rate_limit,
)
from app.api.responses import CONFLICT, TOO_MANY_REQUESTS, UNAUTHORIZED, UNPROCESSABLE
from app.core.rate_limit import enforce_login_limit
from app.schemas.auth import LoginRequest, RefreshRequest, RegisterRequest, TokenPair
from app.schemas.user import UserRead

router = APIRouter(prefix="/auth", tags=["Auth"])

# Ліміт частоти на IP діє на всі ендпоінти, що приймають облікові дані або токени
# (але не на /auth/me, який викликається часто).
RATE_LIMITED = [Depends(enforce_auth_rate_limit)]


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    summary="Реєстрація",
    dependencies=RATE_LIMITED,
    responses={**CONFLICT, **UNPROCESSABLE, **TOO_MANY_REQUESTS},
)
async def register(data: RegisterRequest, service: AuthServiceDep):
    """Створює акаунт із роллю `student`. Пароль зберігається лише як хеш Argon2id.
    Email нормалізується до нижнього регістру й має бути унікальним (409)."""
    return await service.register(data)


@router.post(
    "/login",
    response_model=TokenPair,
    summary="Вхід",
    dependencies=RATE_LIMITED,
    responses={**UNAUTHORIZED, **UNPROCESSABLE, **TOO_MANY_REQUESTS},
)
async def login(
    data: LoginRequest, request: Request, service: AuthServiceDep, limiter: RateLimiterDep
):
    """Повертає пару токенів: `access` (короткий, для заголовка `Authorization: Bearer`)
    та `refresh` (довгий, лише для `/auth/refresh` і `/auth/logout`).
    Невірний email і невірний пароль дають однакову відповідь 401. Кількість спроб для пари
    (IP, email) обмежена: після перевищення — `429` із заголовком `Retry-After`."""
    enforce_login_limit(limiter, request, data.email)
    return await service.login(data.email, data.password)


@router.post(
    "/refresh",
    response_model=TokenPair,
    summary="Оновити пару токенів",
    dependencies=RATE_LIMITED,
    responses={**UNAUTHORIZED, **UNPROCESSABLE, **TOO_MANY_REQUESTS},
)
async def refresh(data: RefreshRequest, service: AuthServiceDep):
    """Ротація: старий refresh-токен стає недійсним, видається нова пара.
    Повторне використання вже використаного токена вважається компрометацією
    і відкликає всю сесію (усі її токени)."""
    return await service.refresh(data.refresh_token)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Вихід (відкликання сесії)",
    dependencies=RATE_LIMITED,
    responses={**UNAUTHORIZED, **UNPROCESSABLE, **TOO_MANY_REQUESTS},
)
async def logout(data: RefreshRequest, service: AuthServiceDep) -> Response:
    """Відкликає сесію refresh-токена: надалі не працюють ні він, ні access-токени цієї
    сесії. Ідемпотентно: повторний виклик також повертає 204."""
    await service.logout(data.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/me",
    response_model=UserRead,
    summary="Поточний користувач",
    responses=UNAUTHORIZED,
)
async def me(current_user: CurrentUserDep):
    """Захищений ендпоінт: потрібен дійсний access-токен (`Authorization: Bearer <token>`)."""
    return current_user
