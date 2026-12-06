"""Збереження матеріалів уроків на диску з валідацією типу, сигнатури та розміру."""

import asyncio
import uuid
from pathlib import Path

from fastapi import UploadFile

from app.core.config import settings
from app.core.exceptions import (
    BusinessRuleError,
    NotFoundError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)

ALLOWED_TYPES: dict[str, str] = {
    "application/pdf": ".pdf",
    "video/mp4": ".mp4",
}
MEDIA_TYPES_BY_EXTENSION: dict[str, str] = {ext: mime for mime, ext in ALLOWED_TYPES.items()}
CHUNK_SIZE = 1024 * 1024


def _matches_signature(content_type: str, head: bytes) -> bool:
    """Перевірка «магічних байтів»: заголовку Content-Type довіряти не можна."""
    if content_type == "application/pdf":
        return head.startswith(b"%PDF-")
    if content_type == "video/mp4":
        return len(head) >= 12 and head[4:8] == b"ftyp"
    return False


class FileStorage:
    """Файлова система як сховище. У мікросервісній версії замінюється на S3/MinIO."""

    @property
    def root(self) -> Path:
        # читається щоразу, тому налаштування можна підмінити в тестах
        return Path(settings.upload_dir).resolve()

    def resolve(self, relative_path: str) -> Path:
        """Абсолютний шлях усередині UPLOAD_DIR (захист від path traversal)."""
        path = (self.root / relative_path).resolve()
        if not path.is_relative_to(self.root):
            raise NotFoundError("File not found")
        return path

    @staticmethod
    def media_type_for(path: Path) -> str:
        return MEDIA_TYPES_BY_EXTENSION.get(path.suffix.lower(), "application/octet-stream")

    async def save_lesson_material(self, lesson_id: int, file: UploadFile) -> str:
        """Валідує й зберігає файл. Повертає шлях відносно UPLOAD_DIR."""
        content_type = (file.content_type or "").split(";")[0].strip().lower()
        extension = ALLOWED_TYPES.get(content_type)
        if extension is None:
            allowed = ", ".join(sorted(ALLOWED_TYPES))
            raise UnsupportedMediaTypeError(
                f"Content type '{content_type or 'unknown'}' is not allowed. Allowed: {allowed}"
            )

        max_bytes = settings.max_upload_size_bytes
        if file.size is not None and file.size > max_bytes:
            raise PayloadTooLargeError(
                f"File exceeds the limit of {settings.max_upload_size_mb} MB"
            )

        head = await file.read(16)
        if not head:
            raise BusinessRuleError("Uploaded file is empty")
        if not _matches_signature(content_type, head):
            raise UnsupportedMediaTypeError(
                f"File content does not match the declared type '{content_type}'"
            )

        # ім'я файлу генерується сервером: оригінальне ім'я клієнта не використовується
        relative_path = f"lessons/{lesson_id}/{uuid.uuid4().hex}{extension}"
        target = self.resolve(relative_path)
        await asyncio.to_thread(target.parent.mkdir, parents=True, exist_ok=True)

        out = await asyncio.to_thread(target.open, "wb")
        completed = False
        try:
            written = 0
            chunk = head
            while chunk:
                written += len(chunk)
                if written > max_bytes:  # запасна перевірка, якщо розмір невідомий наперед
                    raise PayloadTooLargeError(
                        f"File exceeds the limit of {settings.max_upload_size_mb} MB"
                    )
                await asyncio.to_thread(out.write, chunk)
                chunk = await file.read(CHUNK_SIZE)
            completed = True
        finally:
            await asyncio.to_thread(out.close)
            if not completed:
                await asyncio.to_thread(target.unlink, missing_ok=True)
        return relative_path

    async def delete(self, relative_path: str) -> None:
        try:
            path = self.resolve(relative_path)
        except NotFoundError:
            return
        await asyncio.to_thread(path.unlink, missing_ok=True)
