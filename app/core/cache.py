import time
from collections.abc import Callable
from typing import Generic, TypeVar

V = TypeVar("V")


class TTLCache(Generic[V]):
    """Простий in-memory кеш із часом життя записів та обмеженням розміру.

    Без блокувань: усі методи синхронні й не містять await, тому в одному event loop
    вони атомарні. Кеш локальний для процесу (при кількох воркерах кожен має свій).
    """

    def __init__(
        self,
        ttl_seconds: float,
        max_entries: int = 256,
        *,
        time_func: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl_seconds
        self._max_entries = max_entries
        self._time = time_func
        self._store: dict[str, tuple[float, V]] = {}
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> V | None:
        entry = self._store.get(key)
        if entry is None:
            self.misses += 1
            return None
        expires_at, value = entry
        if expires_at <= self._time():
            del self._store[key]
            self.misses += 1
            return None
        self.hits += 1
        return value

    def set(self, key: str, value: V) -> None:
        now = self._time()
        self._store.pop(key, None)  # оновлений запис стає «найновішим»
        if len(self._store) >= self._max_entries:
            self._purge_expired(now)
            while len(self._store) >= self._max_entries:
                self._store.pop(next(iter(self._store)))  # видаляємо найстаріший
        self._store[key] = (now + self._ttl, value)

    def clear(self) -> None:
        self._store.clear()

    def _purge_expired(self, now: float) -> None:
        for key in [k for k, (expires_at, _) in self._store.items() if expires_at <= now]:
            del self._store[key]

    def __len__(self) -> int:
        return len(self._store)
