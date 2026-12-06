"""Фонова задача: сповіщення студентів про новий матеріал уроку (симуляція розсилки)."""

import asyncio
import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Course, Enrollment, Lesson

logger = logging.getLogger(__name__)


async def notify_new_material(
    *, lesson_id: int, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    """Виконується ПІСЛЯ відправлення відповіді клієнту, тому має власну сесію БД
    і ніколи не кидає виняток назовні (помилки лише логуються)."""
    try:
        async with session_factory() as session:
            stmt = (
                select(Lesson.title, Course.title, func.count(Enrollment.id))
                .select_from(Lesson)
                .join(Course, Course.id == Lesson.course_id)
                .outerjoin(Enrollment, Enrollment.course_id == Course.id)
                .where(Lesson.id == lesson_id)
                .group_by(Lesson.id, Course.id)
            )
            row = (await session.execute(stmt)).one_or_none()
        if row is None:
            return
        lesson_title, course_title, students = row

        await asyncio.sleep(0)  # тут був би виклик поштового провайдера / push-сервісу
        logger.info(
            "Notification (simulated): new material in lesson %r of course %r "
            "delivered to %d enrolled students",
            lesson_title,
            course_title,
            students,
        )
    except Exception:
        logger.exception("Failed to send new-material notification for lesson %s", lesson_id)
