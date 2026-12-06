"""Фікстури інтеграційних тестів.

* Окрема БД `<ім'я основної>_test` (або TEST_DATABASE_URL) створюється автоматично.
* Схема створюється один раз за сесію, між тестами таблиці очищаються (TRUNCATE).
* Залежність get_session підміняється на сесії тестової БД, файли пишуться у tmp_path.
"""

import asyncio
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.db.base import Base
from app.db.session import get_session
from app.main import app
from app.models import User, UserRole


def build_test_url() -> URL:
    if settings.test_database_url:
        url = make_url(settings.test_database_url)
    else:
        base = make_url(settings.database_url)
        url = base.set(database=f"{base.database}_test")
    # запобіжник: тести очищають таблиці, тому працюють тільки з БД на кшталт *_test
    if not url.database or not url.database.endswith("_test"):
        raise RuntimeError(f"Test database name must end with '_test', got '{url.database}'")
    return url


async def _prepare_database(url: URL) -> None:
    admin_engine = create_async_engine(
        url.set(database="postgres"), isolation_level="AUTOCOMMIT", poolclass=NullPool
    )
    async with admin_engine.connect() as conn:
        exists = await conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
        )
        if not exists:
            await conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    await admin_engine.dispose()

    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()


@pytest.fixture(scope="session")
def test_db_url() -> URL:
    url = build_test_url()
    asyncio.run(_prepare_database(url))
    return url


@pytest_asyncio.fixture
async def session_factory(test_db_url: URL) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(test_db_url, poolclass=NullPool)
    tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE TABLE {tables} RESTART IDENTITY CASCADE"))
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest_asyncio.fixture
async def client(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[AsyncClient]:
    async def override_get_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def users(session_factory: async_sessionmaker[AsyncSession]) -> dict[str, int]:
    """Тестові користувачі: admin, teacher, student, student2 -> їхні id."""
    specs = {
        "admin": ("admin@test.dev", "Admin", UserRole.ADMIN),
        "teacher": ("teacher@test.dev", "Teacher", UserRole.TEACHER),
        "student": ("student@test.dev", "Student One", UserRole.STUDENT),
        "student2": ("student2@test.dev", "Student Two", UserRole.STUDENT),
    }
    async with session_factory() as session:
        objects = {
            key: User(email=email, full_name=name, role=role)
            for key, (email, name, role) in specs.items()
        }
        session.add_all(objects.values())
        await session.commit()
        return {key: obj.id for key, obj in objects.items()}
