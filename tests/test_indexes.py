"""Захист від регресій у схемі індексів."""

from sqlalchemy import PrimaryKeyConstraint, UniqueConstraint, text

import app.models  # noqa: F401
from app.db.base import Base

EXPECTED_INDEXES = {
    "ix_courses_created_at_id",
    "ix_courses_teacher_id_created_at",
    "ix_courses_published_created_at",
    "ix_enrollments_course_id",
    "ix_progress_lesson_id",
    "ix_quizzes_lesson_id",
    "ix_quiz_submissions_quiz_id",
    "ix_quiz_submissions_student_id",
}


def test_expected_indexes_are_declared_on_models() -> None:
    declared = {index.name for table in Base.metadata.tables.values() for index in table.indexes}
    assert declared >= EXPECTED_INDEXES


def test_every_foreign_key_column_has_a_leading_index() -> None:
    """PostgreSQL не індексує зовнішні ключі автоматично, а без індексу каскадні
    видалення та JOIN-и по FK перетворюються на послідовне сканування таблиці."""
    problems = []
    for table in Base.metadata.tables.values():
        leading = set()
        for index in table.indexes:
            columns = list(index.columns)
            if columns:
                leading.add(columns[0].name)
        for constraint in table.constraints:
            if isinstance(constraint, PrimaryKeyConstraint | UniqueConstraint):
                columns = list(constraint.columns)
                if columns:
                    leading.add(columns[0].name)
        for foreign_key in table.foreign_keys:
            column = foreign_key.parent.name
            if column not in leading:
                problems.append(f"{table.name}.{column}")
    assert not problems, f"Foreign keys without a leading index: {problems}"


async def test_indexes_exist_in_database(session_factory) -> None:
    query = text("SELECT indexname FROM pg_indexes WHERE schemaname = 'public'")
    async with session_factory() as session:
        existing = {row[0] for row in await session.execute(query)}
    assert existing >= EXPECTED_INDEXES


async def test_published_index_is_partial(session_factory) -> None:
    query = text(
        "SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_courses_published_created_at'"
    )
    async with session_factory() as session:
        definition = await session.scalar(query)
    assert definition is not None
    assert "WHERE is_published" in definition
