import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import (
    TokenType,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    password_needs_rehash,
    verify_password,
)
from app.models.enums import UserRole
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.repositories.refresh_token import RefreshTokenRepository
from app.repositories.user import UserRepository
from app.schemas.auth import RegisterRequest, TokenPair


class AuthService:
    """Реєстрація, вхід, ротація refresh-токенів, вихід та автентифікація запитів."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.tokens = RefreshTokenRepository(session)

    # --- реєстрація / вхід ---

    async def register(self, data: RegisterRequest) -> User:
        email = data.email.lower()
        if await self.users.get_by_email(email) is not None:
            raise ConflictError("Email is already registered")

        # Argon2 — ресурсомістка CPU-операція: у окремому потоці, щоб не блокувати event loop
        hashed = await asyncio.to_thread(hash_password, data.password)
        user = User(
            email=email,
            hashed_password=hashed,
            full_name=data.full_name,
            role=UserRole.STUDENT,  # роль ніколи не береться з запиту
        )
        try:
            await self.users.add(user)
            await self.session.commit()
        except IntegrityError as exc:  # гонка двох реєстрацій з однаковим email
            await self.session.rollback()
            raise ConflictError("Email is already registered") from exc
        return user

    async def login(self, email: str, password: str) -> TokenPair:
        user = await self.users.get_by_email(email.lower())
        stored_hash = user.hashed_password if user else None

        # перевірка виконується завжди (для відсутнього користувача — над «пустушкою»)
        password_ok = await asyncio.to_thread(verify_password, password, stored_hash)
        if user is None or not password_ok:
            raise UnauthorizedError("Invalid email or password")

        if stored_hash and password_needs_rehash(stored_hash):
            user.hashed_password = await asyncio.to_thread(hash_password, password)

        pair = await self.start_session(user.id)
        await self.session.commit()
        return pair

    async def start_session(self, user_id: int) -> TokenPair:
        """Нова сесія (нова «родина» refresh-токенів) і пара токенів. Commit — на викликачі.
        Використовується і паролем, і входом через OAuth."""
        return await self._issue_pair(user_id, session_id=uuid.uuid4().hex)

    # --- refresh / logout ---

    async def refresh(self, refresh_token: str) -> TokenPair:
        payload = decode_token(refresh_token, TokenType.REFRESH)
        record = await self.tokens.get_by_jti_for_update(payload.jti)
        if (
            record is None
            or record.user_id != payload.user_id
            or record.family_id != payload.session_id
        ):
            raise UnauthorizedError("Invalid refresh token")

        if record.revoked_at is not None:
            # Уже використаний/відкликаний токен пред'явлено знову: можливе викрадення.
            # Відкликаємо всю сесію, щоб вимкнути й токен зловмисника, і «законний».
            await self.tokens.revoke_family(record.family_id)
            await self.session.commit()
            raise UnauthorizedError("Refresh token has been revoked")

        now = datetime.now(UTC)
        if record.expires_at <= now:
            raise UnauthorizedError("Refresh token has expired")

        user = await self.users.get(record.user_id)
        if user is None:
            raise UnauthorizedError("Invalid refresh token")

        record.revoked_at = now  # ротація: старий токен більше не діє
        pair = await self._issue_pair(user.id, session_id=record.family_id)
        await self.session.commit()
        return pair

    async def logout(self, refresh_token: str) -> None:
        """Відкликає сесію. Підпис перевіряється, строк дії — ні: вийти можна і з простроченим
        токеном. Операція ідемпотентна: невідома або вже відкликана сесія — не помилка."""
        payload = decode_token(refresh_token, TokenType.REFRESH, verify_exp=False)
        record = await self.tokens.get_by_jti_for_update(payload.jti)
        if record is None or record.family_id != payload.session_id:
            return
        await self.tokens.revoke_family(record.family_id)
        await self.session.commit()

    # --- автентифікація запиту ---

    async def authenticate(self, access_token: str) -> User:
        payload = decode_token(access_token, TokenType.ACCESS)
        user = await self.users.get(payload.user_id)
        if user is None:
            raise UnauthorizedError("Invalid token")
        # access-токен діє, лише доки жива його сесія: після logout він перестає працювати
        # одразу, а не тільки після завершення свого короткого життя
        if not await self.tokens.has_active_session(payload.session_id, user.id):
            raise UnauthorizedError("Session has been revoked")
        return user

    # --- внутрішнє ---

    async def _issue_pair(self, user_id: int, *, session_id: str) -> TokenPair:
        now = datetime.now(UTC)
        jti = uuid.uuid4().hex
        expires_at = now + timedelta(days=settings.refresh_token_expire_days)
        await self.tokens.add(
            RefreshToken(user_id=user_id, jti=jti, family_id=session_id, expires_at=expires_at)
        )
        return TokenPair(
            access_token=create_access_token(user_id, session_id, now=now),
            refresh_token=create_refresh_token(
                user_id, session_id, jti, now=now, expires_at=expires_at
            ),
            expires_in=settings.access_token_expire_minutes * 60,
        )
