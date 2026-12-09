import re

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, OAuthError
from app.core.oauth_state import create_state, verify_state
from app.integrations.github_oauth import PROVIDER_NAME, GitHubOAuthClient, GitHubProfile
from app.models.enums import UserRole
from app.models.user import User
from app.repositories.user import UserRepository
from app.schemas.auth import TokenPair
from app.services.auth import AuthService

PROVIDER_ERROR_CODE = re.compile(r"^[a-z_]{1,64}$")


class OAuthService:
    """Вхід через GitHub: створення акаунта, вхід у наявний, прив'язка до облікового запису.

    Політика ідентичності: акаунт впізнається за (provider, id провайдера), а НЕ за email.
    Автоматично зливати акаунти за збігом email небезпечно: реєстрація за паролем не
    підтверджує email, тож зловмисник міг би «зайняти» чужу адресу заздалегідь і отримати
    доступ після першого входу жертви через GitHub. Прив'язка — лише явна, зі свого акаунта.
    """

    def __init__(self, session: AsyncSession, client: GitHubOAuthClient) -> None:
        self.session = session
        self.client = client
        self.users = UserRepository(session)
        self.auth = AuthService(session)

    def begin(self, *, link_user_id: int | None = None) -> tuple[str, str]:
        """Повертає (URL авторизації GitHub, state). State слід покласти в cookie."""
        self.client.ensure_configured()
        state = create_state(link_user_id=link_user_id)
        return self.client.build_authorization_url(state), state

    async def complete(
        self,
        *,
        code: str | None,
        state: str | None,
        cookie_state: str | None,
        error: str | None,
    ) -> TokenPair:
        self.client.ensure_configured()
        # 1) спершу state (CSRF): без нього жодних звернень до GitHub
        state_info = verify_state(state, cookie_state)

        # 2) відмова користувача або помилка на боці провайдера
        if error:
            reason = error if PROVIDER_ERROR_CODE.match(error) else "unknown_error"
            raise OAuthError(f"GitHub authorization failed: {reason}")
        if not code:
            raise OAuthError("Missing authorization code")

        # 3) обмін коду на токен і читання профілю
        access_token = await self.client.exchange_code(code)
        profile = await self.client.fetch_profile(access_token)

        if state_info.link_user_id is not None:
            return await self._link(state_info.link_user_id, profile)
        return await self._login_or_register(profile)

    async def _login_or_register(self, profile: GitHubProfile) -> TokenPair:
        user = await self.users.get_by_oauth(PROVIDER_NAME, str(profile.id))
        if user is None:
            if profile.email is None:
                raise OAuthError("Your GitHub account has no verified email address")
            email = profile.email.lower()
            if await self.users.get_by_email(email) is not None:
                raise ConflictError(
                    "An account with this email already exists. Sign in with your password "
                    "and link GitHub from your account instead"
                )
            user = User(
                email=email,
                full_name=(profile.name or profile.login)[:255],
                role=UserRole.STUDENT,  # роль ніколи не береться від провайдера
                hashed_password=None,
                oauth_provider=PROVIDER_NAME,
                oauth_id=str(profile.id),
            )
            try:
                await self.users.add(user)
                await self.session.commit()
            except IntegrityError as exc:  # гонка двох перших входів
                await self.session.rollback()
                raise ConflictError("This account already exists, please try again") from exc

        pair = await self.auth.start_session(user.id)
        await self.session.commit()
        return pair

    async def _link(self, user_id: int, profile: GitHubProfile) -> TokenPair:
        user = await self.users.get(user_id)
        if user is None:
            raise OAuthError("The account to link no longer exists")
        if user.oauth_provider is not None:
            raise ConflictError("This account is already linked to an OAuth provider")
        existing = await self.users.get_by_oauth(PROVIDER_NAME, str(profile.id))
        if existing is not None:
            raise ConflictError("This GitHub account is already linked to another user")

        user.oauth_provider = PROVIDER_NAME
        user.oauth_id = str(profile.id)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("This GitHub account is already linked to another user") from exc

        pair = await self.auth.start_session(user.id)
        await self.session.commit()
        return pair
