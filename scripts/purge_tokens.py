"""Видаляє прострочені refresh-токени з БД. Запускайте за розкладом (cron / systemd timer).

python -m scripts.purge_tokens
"""

import asyncio

from app.db.session import AsyncSessionLocal, engine
from app.repositories.refresh_token import RefreshTokenRepository


async def purge() -> None:
    async with AsyncSessionLocal() as session:
        deleted = await RefreshTokenRepository(session).delete_expired()
        await session.commit()
    print(f"Видалено прострочених refresh-токенів: {deleted}")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(purge())
