from sqlalchemy import delete, func, select, update

from app.models.refresh_token import RefreshToken
from app.repositories.base import BaseRepository


class RefreshTokenRepository(BaseRepository[RefreshToken]):
    model = RefreshToken

    async def get_by_jti_for_update(self, jti: str) -> RefreshToken | None:
        """SELECT ... FOR UPDATE: два одночасні refresh з тим самим токеном виконуються
        по черзі, тому другий гарантовано побачить відкликання першого."""
        stmt = select(RefreshToken).where(RefreshToken.jti == jti).with_for_update()
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def has_active_session(self, family_id: str, user_id: int) -> bool:
        stmt = (
            select(RefreshToken.id)
            .where(
                RefreshToken.family_id == family_id,
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > func.now(),
            )
            .limit(1)
        )
        return await self.session.scalar(stmt) is not None

    async def revoke_family(self, family_id: str) -> None:
        """Відкликає всю сесію: усі ще не відкликані токени з цим family_id."""
        stmt = (
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=func.now())
        )
        await self.session.execute(stmt)

    async def delete_expired(self) -> int:
        """Прибирання: прострочені токени вже ні до чого (їх не прийме й сам JWT)."""
        result = await self.session.execute(
            delete(RefreshToken).where(RefreshToken.expires_at < func.now())
        )
        return result.rowcount or 0
