from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.enrollment import Enrollment
    from app.models.lesson import Lesson


class Progress(Base):
    __tablename__ = "progress"
    __table_args__ = (
        # UNIQUE(enrollment_id, lesson_id) покриває enrollment_id; lesson_id — окремо (FK)
        UniqueConstraint("enrollment_id", "lesson_id", name="uq_progress_enrollment_id_lesson_id"),
        Index("ix_progress_lesson_id", "lesson_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    enrollment_id: Mapped[int] = mapped_column(ForeignKey("enrollments.id", ondelete="CASCADE"))
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"))
    is_completed: Mapped[bool] = mapped_column(Boolean, server_default=false())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    enrollment: Mapped[Enrollment] = relationship(back_populates="progress_records")
    lesson: Mapped[Lesson] = relationship(back_populates="progress_records")
