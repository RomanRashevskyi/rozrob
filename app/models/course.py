from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text, false, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.enrollment import Enrollment
    from app.models.lesson import Lesson
    from app.models.user import User


class Course(Base):
    __tablename__ = "courses"
    __table_args__ = (
        # GET /courses без фільтрів: ORDER BY created_at DESC, id DESC LIMIT n
        Index("ix_courses_created_at_id", "created_at", "id"),
        # GET /courses?teacher_id=...: фільтр + сортування (також покриває FK teacher_id)
        Index("ix_courses_teacher_id_created_at", "teacher_id", "created_at", "id"),
        # GET /courses?is_published=true: частковий індекс лише для опублікованих
        Index(
            "ix_courses_published_created_at",
            "created_at",
            "id",
            postgresql_where=text("is_published"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    is_published: Mapped[bool] = mapped_column(Boolean, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    teacher: Mapped[User] = relationship(back_populates="courses")
    lessons: Mapped[list[Lesson]] = relationship(
        back_populates="course",
        order_by="Lesson.order_index",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    enrollments: Mapped[list[Enrollment]] = relationship(
        back_populates="course",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
