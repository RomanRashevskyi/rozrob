from collections.abc import Sequence
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.core.permissions import can_view_course, ensure_can_manage_course
from app.models.course import Course
from app.models.lesson import Lesson
from app.models.user import User
from app.repositories.course import CourseRepository
from app.repositories.lesson import LessonRepository
from app.schemas.lesson import LessonCreate, LessonUpdate
from app.services.base import BaseService
from app.services.storage import FileStorage


class LessonService(BaseService[Lesson]):
    entity_name = "Lesson"
    repo: LessonRepository

    def __init__(self, session: AsyncSession, storage: FileStorage | None = None) -> None:
        super().__init__(session, LessonRepository(session))
        self.courses = CourseRepository(session)
        self.storage = storage or FileStorage()

    # --- перевірки доступу ---

    async def _course_or_404(self, course_id: int) -> Course:
        course = await self.courses.get(course_id)
        if course is None:
            raise NotFoundError(f"Course with id={course_id} not found")
        return course

    async def _viewable_course(self, user: User, course_id: int) -> Course:
        course = await self._course_or_404(course_id)
        if not can_view_course(user, course):
            raise NotFoundError(f"Course with id={course_id} not found")
        return course

    async def _manageable_course(self, user: User, course_id: int) -> Course:
        course = await self._viewable_course(user, course_id)
        ensure_can_manage_course(user, course.teacher_id)
        return course

    async def _lesson_with_course(self, lesson_id: int) -> tuple[Lesson, Course]:
        lesson = await self.get_or_404(lesson_id)
        return lesson, await self._course_or_404(lesson.course_id)

    async def get_viewable(self, user: User, lesson_id: int) -> Lesson:
        lesson, course = await self._lesson_with_course(lesson_id)
        if not can_view_course(user, course):
            raise NotFoundError(f"Lesson with id={lesson_id} not found")
        return lesson

    async def _get_manageable(self, user: User, lesson_id: int) -> Lesson:
        lesson, course = await self._lesson_with_course(lesson_id)
        if not can_view_course(user, course):
            raise NotFoundError(f"Lesson with id={lesson_id} not found")
        ensure_can_manage_course(user, course.teacher_id)
        return lesson

    # --- уроки ---

    async def list_for_course(
        self,
        user: User,
        course_id: int,
        *,
        search: str | None,
        sort_by: str,
        descending: bool,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Lesson], int]:
        await self._viewable_course(user, course_id)
        return await self.repo.search(
            course_id=course_id,
            search=search,
            sort_by=sort_by,
            descending=descending,
            limit=limit,
            offset=offset,
        )

    async def create(self, user: User, course_id: int, data: LessonCreate) -> Lesson:
        await self._manageable_course(user, course_id)
        order_index = (
            data.order_index
            if data.order_index is not None
            else await self.repo.next_order_index(course_id)
        )
        lesson = Lesson(
            course_id=course_id,
            title=data.title,
            content=data.content,
            order_index=order_index,
        )
        try:
            await self.repo.add(lesson)
            await self.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                f"Lesson with order_index={order_index} already exists in course id={course_id}"
            ) from exc
        return lesson

    async def update(self, user: User, lesson_id: int, data: LessonUpdate) -> Lesson:
        lesson = await self._get_manageable(user, lesson_id)
        changes = data.model_dump(exclude_unset=True)
        for field, value in changes.items():
            setattr(lesson, field, value)
        try:
            await self.session.flush()
            await self.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                f"Lesson with order_index={changes.get('order_index')} already exists "
                "in this course"
            ) from exc
        return lesson

    async def delete(self, user: User, lesson_id: int) -> None:
        lesson = await self._get_manageable(user, lesson_id)
        material = lesson.material_url
        await self.repo.delete(lesson)
        await self.commit()
        if material:
            await self.storage.delete(material)

    # --- матеріали уроку (PDF / MP4) ---

    async def upload_material(self, user: User, lesson_id: int, file: UploadFile) -> Lesson:
        lesson = await self._get_manageable(user, lesson_id)
        old_path = lesson.material_url

        new_path = await self.storage.save_lesson_material(lesson_id, file)
        lesson.material_url = new_path
        try:
            await self.commit()
        except Exception:
            await self.session.rollback()
            await self.storage.delete(new_path)  # не залишаємо «осиротілий» файл
            raise

        if old_path:
            await self.storage.delete(old_path)
        return lesson

    async def get_material(self, user: User, lesson_id: int) -> tuple[Path, str]:
        lesson = await self.get_viewable(user, lesson_id)
        if not lesson.material_url:
            raise NotFoundError(f"Lesson with id={lesson_id} has no material")
        path = self.storage.resolve(lesson.material_url)
        if not path.is_file():
            raise NotFoundError("Material file is missing on the server")
        return path, self.storage.media_type_for(path)

    async def delete_material(self, user: User, lesson_id: int) -> None:
        lesson = await self._get_manageable(user, lesson_id)
        old_path = lesson.material_url
        if not old_path:
            raise NotFoundError(f"Lesson with id={lesson_id} has no material")
        lesson.material_url = None
        await self.commit()
        await self.storage.delete(old_path)

    # --- зовнішнє відео (метадані підтягуються у фоні) ---

    async def attach_external_video(self, user: User, lesson_id: int, url: str) -> Lesson:
        """Фіксує посилання зі статусом pending; метадані дозавантажує фонова задача."""
        lesson = await self._get_manageable(user, lesson_id)
        lesson.external_video_metadata = {"url": url, "status": "pending"}
        await self.commit()
        return lesson

    async def clear_external_video(self, user: User, lesson_id: int) -> None:
        lesson = await self._get_manageable(user, lesson_id)
        if lesson.external_video_metadata is None:
            raise NotFoundError(f"Lesson with id={lesson_id} has no external video")
        lesson.external_video_metadata = None
        await self.commit()
