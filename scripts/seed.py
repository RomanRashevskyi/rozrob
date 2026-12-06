"""Створює тестових користувачів (без паролів) для ручної перевірки API.

Запуск з кореня проєкту:  python -m scripts.seed
Скрипт ідемпотентний: існуючі email повторно не створюються.
Пароль не встановлюється — вхід з'явиться на Етапі 5 (JWT).
"""

import asyncio

from sqlalchemy import select

from app.db.session import AsyncSessionLocal, engine
from app.models import User, UserRole

SEED_USERS = [
    ("admin@example.com", "Адмін Адмінович", UserRole.ADMIN),
    ("teacher@example.com", "Олена Викладач", UserRole.TEACHER),
    ("student1@example.com", "Іван Студент", UserRole.STUDENT),
    ("student2@example.com", "Марія Студентка", UserRole.STUDENT),
]


async def seed() -> None:
    async with AsyncSessionLocal() as session:
        for email, full_name, role in SEED_USERS:
            existing = await session.scalar(select(User).where(User.email == email))
            if existing is None:
                session.add(User(email=email, full_name=full_name, role=role))
        await session.commit()

        users = (await session.execute(select(User).order_by(User.id))).scalars().all()
        print("Користувачі в БД:")
        for user in users:
            print(f"  id={user.id:<3} role={user.role.value:<8} {user.email}")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
