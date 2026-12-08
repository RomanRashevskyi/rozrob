"""Фікстури інтеграційних тестів.

* Окрема БД `<ім'я основної>_test` (або TEST_DATABASE_URL) створюється автоматично.
* Схема створюється один раз за сесію, між тестами таблиці очищаються (TRUNCATE).
* get_session / get_session_factory підміняються на тестову БД, файли пишуться у tmp_path.
* Зовнішній oEmbed-API замінено на httpx.MockTransport: тести не ходять в інтернет.
* `auth` — готові заголовки Authorization для кожної ролі (справжні access-токени
  з активною сесією в БД), тож усі перевірки проходять через реальну автентифікацію.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.cache import TTLCache
from app.core.config import settings
from app.core.security import create_access_token
from app.db.base import Base
from app.db.session import get_session, get_session_factory
from app.integrations.video_metadata import VideoMetadataClient, get_video_metadata_client
from app.main import app
from app.models import RefreshToken, User, UserRole

SAMPLE_OEMBED: dict[str, Any] = {
    "title": "Intro to Python",
    "author_name": "Test Channel",
    "author_url": "https://www.youtube.com/@test",
    "provider_name": "YouTube",
    "thumbnail_url": "https://i.ytimg.com/vi/abc/hqdefault.jpg",
    "width": 480,
    "height": 270,
    "html": "<iframe src='https://example.test'></iframe>",
    "type": "video",
    "version": "1.0",
}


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


class FakeOEmbed:
    """Імітація oEmbed-провайдера. `queue` — відповіді (або винятки) для найближчих запитів;
    коли черга порожня, повертається успішна відповідь SAMPLE_OEMBED."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.queue: list[httpx.Response | Exception] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.queue:
            item = self.queue.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        return httpx.Response(200, json=SAMPLE_OEMBED)


@pytest_asyncio.fixture
async def oembed() -> AsyncIterator[FakeOEmbed]:
    fake = FakeOEmbed()
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(fake.handle))
    video_client = VideoMetadataClient(
        http_client,
        TTLCache(ttl_seconds=60, max_entries=100),
        max_retries=2,
        backoff_seconds=0,
    )
    app.dependency_overrides[get_video_metadata_client] = lambda: video_client
    yield fake
    await http_client.aclose()
    app.dependency_overrides.pop(get_video_metadata_client, None)


@pytest_asyncio.fixture
async def client(
    session_factory: async_sessionmaker[AsyncSession],
    oembed: FakeOEmbed,
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[AsyncClient]:
    async def override_get_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def users(session_factory: async_sessionmaker[AsyncSession]) -> dict[str, int]:
    """Тестові користувачі -> їхні id: admin, teacher, teacher2, student, student2."""
    specs = {
        "admin": ("admin@test.dev", "Admin", UserRole.ADMIN),
        "teacher": ("teacher@test.dev", "Teacher", UserRole.TEACHER),
        "teacher2": ("teacher2@test.dev", "Teacher Two", UserRole.TEACHER),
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


@pytest_asyncio.fixture
async def auth(
    session_factory: async_sessionmaker[AsyncSession], users: dict[str, int]
) -> dict[str, dict[str, str]]:
    """Заголовки Authorization для кожного тестового користувача: auth["teacher"] тощо."""
    expires_at = datetime.now(UTC) + timedelta(days=7)
    headers: dict[str, dict[str, str]] = {}
    async with session_factory() as session:
        for key, user_id in users.items():
            session_id = uuid.uuid4().hex
            session.add(
                RefreshToken(
                    user_id=user_id,
                    jti=uuid.uuid4().hex,
                    family_id=session_id,
                    expires_at=expires_at,
                )
            )
            token = create_access_token(user_id, session_id)
            headers[key] = {"Authorization": f"Bearer {token}"}
        await session.commit()
    return headers
