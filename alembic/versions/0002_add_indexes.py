"""add indexes for hot queries and foreign keys

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-08 12:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # courses: список, фільтр за викладачем, фільтр за публікацією
    op.create_index(op.f("ix_courses_created_at_id"), "courses", ["created_at", "id"])
    op.create_index(
        op.f("ix_courses_teacher_id_created_at"),
        "courses",
        ["teacher_id", "created_at", "id"],
    )
    op.create_index(
        op.f("ix_courses_published_created_at"),
        "courses",
        ["created_at", "id"],
        postgresql_where=sa.text("is_published"),
    )
    # зовнішні ключі без власного індексу (PostgreSQL не створює їх автоматично)
    op.create_index(op.f("ix_enrollments_course_id"), "enrollments", ["course_id"])
    op.create_index(op.f("ix_progress_lesson_id"), "progress", ["lesson_id"])
    op.create_index(op.f("ix_quizzes_lesson_id"), "quizzes", ["lesson_id"])
    op.create_index(op.f("ix_quiz_submissions_quiz_id"), "quiz_submissions", ["quiz_id"])
    op.create_index(op.f("ix_quiz_submissions_student_id"), "quiz_submissions", ["student_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_quiz_submissions_student_id"), table_name="quiz_submissions")
    op.drop_index(op.f("ix_quiz_submissions_quiz_id"), table_name="quiz_submissions")
    op.drop_index(op.f("ix_quizzes_lesson_id"), table_name="quizzes")
    op.drop_index(op.f("ix_progress_lesson_id"), table_name="progress")
    op.drop_index(op.f("ix_enrollments_course_id"), table_name="enrollments")
    op.drop_index(op.f("ix_courses_published_created_at"), table_name="courses")
    op.drop_index(op.f("ix_courses_teacher_id_created_at"), table_name="courses")
    op.drop_index(op.f("ix_courses_created_at_id"), table_name="courses")
