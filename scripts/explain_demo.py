"""Вимірюваний ефект індексів: EXPLAIN (ANALYZE, BUFFERS) до і після.

Скрипт працює в ОКРЕМІЙ БД `<основна>_bench` (створюється автоматично), тож робочі дані не
чіпаються. Він наповнює її тестовими даними (за замовчуванням ~100 тис. курсів і ~300 тис.
записів), тимчасово видаляє індекси Етапу 4, вимірює запити, відновлює індекси та вимірює знову.

Запуск з кореня проєкту:
    python -m scripts.explain_demo               # стандартний обсяг
    python -m scripts.explain_demo --rows 20000  # менший обсяг
    python -m scripts.explain_demo --plans       # показати повні плани виконання
    python -m scripts.explain_demo --reset       # перестворити схему й дані
"""

import argparse
import asyncio
import re
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

import app.models  # noqa: F401  (реєструє моделі в metadata)
from app.core.config import settings
from app.db.base import Base

NEW_INDEX_NAMES = frozenset(
    {
        "ix_courses_created_at_id",
        "ix_courses_teacher_id_created_at",
        "ix_courses_published_created_at",
        "ix_enrollments_course_id",
        "ix_progress_lesson_id",
        "ix_quizzes_lesson_id",
        "ix_quiz_submissions_quiz_id",
        "ix_quiz_submissions_student_id",
    }
)

SCAN_RE = re.compile(
    r"(Seq Scan|Index Only Scan|Index Scan|Bitmap Heap Scan)(?: Backward)?"
    r"(?: using (\S+))? on (\S+)"
)
TIME_RE = re.compile(r"Execution Time: ([\d.]+) ms")
TRIGGER_RE = re.compile(r"Trigger for constraint (\S+): time=([\d.]+)")


@dataclass(frozen=True)
class Query:
    title: str
    sql: str


@dataclass(frozen=True)
class Measurement:
    millis: float
    plan: str

    @property
    def scan(self) -> str:
        match = SCAN_RE.search(self.plan)
        if not match:
            return "-"
        kind, index, table = match.groups()
        return f"{kind} using {index}" if index else f"{kind} on {table}"

    @property
    def triggers(self) -> list[tuple[str, float]]:
        return [(name, float(ms)) for name, ms in TRIGGER_RE.findall(self.plan)]


def bench_url() -> URL:
    base = make_url(settings.database_url)
    return base.set(database=f"{base.database}_bench")


async def ensure_database(url: URL) -> None:
    admin_engine = create_async_engine(
        url.set(database="postgres"), isolation_level="AUTOCOMMIT", poolclass=NullPool
    )
    async with admin_engine.connect() as conn:
        exists = await conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
        )
        if not exists:
            await conn.execute(text(f'CREATE DATABASE "{url.database}"'))
            print(f"Створено БД {url.database}")
    await admin_engine.dispose()


async def seed_if_empty(engine: AsyncEngine, courses: int) -> None:
    teachers = max(10, courses // 1000)
    students = max(100, courses // 50)
    per_student = max(5, 3 * courses // students)

    async with engine.begin() as conn:
        if await conn.scalar(text("SELECT count(*) FROM users")):
            print("Тестові дані вже є (використайте --reset, щоб створити заново).")
            return

        print(f"Наповнення: {courses} курсів, {teachers} викладачів, {students} студентів...")
        await conn.execute(
            text(
                "INSERT INTO users (email, full_name, role) "
                "SELECT 'teacher' || g || '@bench.dev', 'Teacher ' || g, 'teacher'::user_role "
                "FROM generate_series(1, :n) g"
            ),
            {"n": teachers},
        )
        await conn.execute(
            text(
                "INSERT INTO users (email, full_name, role) "
                "SELECT 'student' || g || '@bench.dev', 'Student ' || g, 'student'::user_role "
                "FROM generate_series(1, :n) g"
            ),
            {"n": students},
        )
        # 5% курсів опубліковано; created_at рівномірно розкиданий у минулому
        await conn.execute(
            text(
                "WITH t AS (SELECT array_agg(id ORDER BY id) AS ids FROM users "
                "           WHERE role = 'teacher') "
                "INSERT INTO courses (title, description, teacher_id, is_published, created_at) "
                "SELECT 'Course ' || g, 'Description of course ' || g, "
                "       t.ids[((g - 1) % cardinality(t.ids)) + 1], (g % 20 = 0), "
                "       now() - (g * interval '1 minute') "
                "FROM generate_series(1, :n) g CROSS JOIN t"
            ),
            {"n": courses},
        )
        await conn.execute(
            text(
                "CREATE TEMP TABLE _s AS SELECT id, row_number() OVER (ORDER BY id) AS n "
                "FROM users WHERE role = 'student'"
            )
        )
        await conn.execute(
            text(
                "CREATE TEMP TABLE _c AS "
                "SELECT id, row_number() OVER (ORDER BY id) AS n FROM courses"
            )
        )
        # кожен студент записаний на per_student «розкиданих» курсів
        await conn.execute(
            text(
                "INSERT INTO enrollments (student_id, course_id) "
                "SELECT s.id, c.id FROM _s s "
                "CROSS JOIN generate_series(1, :per) k "
                "JOIN _c c ON c.n = ((s.n * 7919 + k * 104729) % :courses) + 1 "
                "ON CONFLICT DO NOTHING"
            ),
            {"per": per_student, "courses": courses},
        )
    async with engine.begin() as conn:
        await conn.execute(text("ANALYZE"))
    async with engine.connect() as conn:
        n_enrollments = await conn.scalar(text("SELECT count(*) FROM enrollments"))
    print(f"Готово: {courses} курсів, {n_enrollments} записів на курси.\n")


def new_indexes() -> list:
    return [
        index
        for table in Base.metadata.tables.values()
        for index in table.indexes
        if index.name in NEW_INDEX_NAMES
    ]


async def set_indexes(engine: AsyncEngine, *, present: bool) -> None:
    async with engine.begin() as conn:
        if present:

            def create_all(sync_conn) -> None:
                for index in new_indexes():
                    index.create(sync_conn, checkfirst=True)

            await conn.run_sync(create_all)
        else:
            for name in sorted(NEW_INDEX_NAMES):
                await conn.execute(text(f'DROP INDEX IF EXISTS "{name}"'))
        await conn.execute(text("ANALYZE"))


async def explain(engine: AsyncEngine, query: Query, repeats: int = 3) -> Measurement:
    """Найкращий із кількох запусків (тепла кеш-пам'ять). Кожен запуск у транзакції
    з відкатом: так безпечно вимірювати й DELETE."""
    best: Measurement | None = None
    for _ in range(repeats):
        async with engine.connect() as conn:
            rows = await conn.execute(text(f"EXPLAIN (ANALYZE, BUFFERS) {query.sql}"))
            plan = "\n".join(row[0] for row in rows)
            await conn.rollback()
        match = TIME_RE.search(plan)
        millis = float(match.group(1)) if match else float("inf")
        if best is None or millis < best.millis:
            best = Measurement(millis, plan)
    assert best is not None
    return best


def build_queries(teacher_id: int, course_id: int) -> list[Query]:
    order = "ORDER BY created_at DESC, id DESC LIMIT 20"
    return [
        Query(
            "Q1  Курси викладача (teacher_id + сортування)",
            f"SELECT * FROM courses WHERE teacher_id = {teacher_id} {order}",
        ),
        Query("Q2  Список курсів за замовчуванням", f"SELECT * FROM courses {order}"),
        Query(
            "Q3  Опубліковані курси (is_published = true)",
            f"SELECT * FROM courses WHERE is_published {order}",
        ),
        Query(
            "Q4  Записи на курс (enrollments.course_id)",
            f"SELECT * FROM enrollments WHERE course_id = {course_id}",
        ),
        Query(
            "Q5  Видалення курсу (перевірка FK-каскаду)",
            f"DELETE FROM courses WHERE id = {course_id}",
        ),
    ]


def report(queries: list[Query], before: list[Measurement], after: list[Measurement], plans: bool):
    print("=" * 100)
    print(f"{'Запит':<52}{'до, мс':>12}{'після, мс':>12}{'прискорення':>14}")
    print("-" * 100)
    for query, b, a in zip(queries, before, after, strict=True):
        speedup = b.millis / a.millis if a.millis > 0 else float("inf")
        print(f"{query.title:<52}{b.millis:>12.3f}{a.millis:>12.3f}{speedup:>13.1f}x")
    print("=" * 100)

    for query, b, a in zip(queries, before, after, strict=True):
        print(f"\n{query.title}")
        print(f"  до:    {b.scan}")
        print(f"  після: {a.scan}")
        for label, measurement in (("до", b), ("після", a)):
            for name, millis in measurement.triggers:
                print(f"  FK-тригер ({label}): {name} — {millis:.3f} мс")
        if plans:
            print("\n  --- план ДО ---\n" + indent(b.plan))
            print("\n  --- план ПІСЛЯ ---\n" + indent(a.plan))


def indent(text_value: str) -> str:
    return "\n".join("    " + line for line in text_value.splitlines())


async def run(rows: int, reset: bool, plans: bool) -> None:
    if settings.environment == "prod":
        raise SystemExit("Демонстрацію не можна запускати в production.")

    url = bench_url()
    await ensure_database(url)
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            if reset:
                await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        await seed_if_empty(engine, rows)

        async with engine.connect() as conn:
            teacher_id = await conn.scalar(text("SELECT min(id) FROM users WHERE role = 'teacher'"))
            course_id = await conn.scalar(
                text(
                    "SELECT course_id FROM enrollments "
                    "GROUP BY course_id ORDER BY count(*) DESC, course_id LIMIT 1"
                )
            )
        queries = build_queries(teacher_id, course_id)

        try:
            print("Вимірювання БЕЗ індексів Етапу 4...")
            await set_indexes(engine, present=False)
            before = [await explain(engine, query) for query in queries]

            print("Вимірювання З індексами Етапу 4...")
            await set_indexes(engine, present=True)
            after = [await explain(engine, query) for query in queries]
        finally:
            await set_indexes(engine, present=True)  # завжди повертаємо індекси

        report(queries, before, after, plans)
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rows", type=int, default=100_000, help="кількість курсів")
    parser.add_argument("--reset", action="store_true", help="перестворити схему й дані")
    parser.add_argument("--plans", action="store_true", help="показати повні плани")
    args = parser.parse_args()
    asyncio.run(run(args.rows, args.reset, args.plans))


if __name__ == "__main__":
    main()
