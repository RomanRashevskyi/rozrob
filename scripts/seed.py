"""Створює тестових користувачів із валідними Argon2id-хешами паролів.

Запуск з кореня проєкту:  python -m scripts.seed
Скрипт ідемпотентний: нові користувачі створюються, а існуючі без пароля (створені на
Етапі 2) отримують хеш. Користувачі, які вже мають пароль, не змінюються.

ТІЛЬКИ ДЛЯ РОЗРОБКИ: у production скрипт відмовляється працювати.
"""

import asyncio

from sqlalchemy import select

from app.core.config import settings
from app.core.security import hash_password
from app.db.session import AsyncSessionLocal, engine
from app.models import User, UserRole

DEV_PASSWORD = "Password123!"

SEED_USERS = [
    ("admin@example.com", "Адмін Адмінович", UserRole.ADMIN),
    ("teacher@example.com", "Олена Викладач", UserRole.TEACHER),
    ("student1@example.com", "Іван Студент", UserRole.STUDENT),
    ("student2@example.com", "Марія Студентка", UserRole.STUDENT),
]


async def seed() -> None:
    if settings.environment == "prod":
        raise SystemExit("seed не можна запускати в production.")

    async with AsyncSessionLocal() as session:
        for email, full_name, role in SEED_USERS:
            user = await session.scalar(select(User).where(User.email == email))
            if user is None:
                session.add(
                    User(
                        email=email,
                        full_name=full_name,
                        role=role,
                        hashed_password=await asyncio.to_thread(hash_password, DEV_PASSWORD),
                    )
                )
            elif user.hashed_password is None:
                user.hashed_password = await asyncio.to_thread(hash_password, DEV_PASSWORD)
        await session.commit()

        users = (await session.execute(select(User).order_by(User.id))).scalars().all()
        print(f"Користувачі в БД (пароль тестових акаунтів: {DEV_PASSWORD}):")
        for user in users:
            print(f"  id={user.id:<3} role={user.role.value:<8} {user.email}")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
