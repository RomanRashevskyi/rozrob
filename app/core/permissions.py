"""Політики доступу (RBAC + власність). Чисті функції без доступу до БД.

Ролі (UserRole):
  admin   — керує будь-якими курсами, змінює ролі;
  teacher — створює курси й керує лише своїми;
  student — записується на опубліковані курси (для себе) й переглядає каталог.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.core.exceptions import ForbiddenError
from app.models.enums import UserRole

if TYPE_CHECKING:
    from app.models.course import Course
    from app.models.user import User


def can_manage_course(user: User, teacher_id: int) -> bool:
    """Редагувати/видаляти курс, його уроки та матеріали: адмін або викладач-власник."""
    if user.role == UserRole.ADMIN:
        return True
    return user.role == UserRole.TEACHER and user.id == teacher_id


def can_view_course(user: User, course: Course) -> bool:
    """Опубліковані курси бачать усі авторизовані; чернетки — лише власник і адмін."""
    return course.is_published or can_manage_course(user, course.teacher_id)


def ensure_can_manage_course(user: User, teacher_id: int) -> None:
    if not can_manage_course(user, teacher_id):
        raise ForbiddenError("Only the course owner or an administrator can modify this course")
