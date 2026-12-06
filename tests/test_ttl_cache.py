from app.core.cache import TTLCache


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_returns_cached_value_until_ttl_expires() -> None:
    clock = Clock()
    cache: TTLCache[str] = TTLCache(ttl_seconds=10, time_func=clock)
    cache.set("a", "value")

    assert cache.get("a") == "value"
    clock.now += 9.9
    assert cache.get("a") == "value"
    clock.now += 0.2
    assert cache.get("a") is None
    assert len(cache) == 0


def test_counts_hits_and_misses() -> None:
    cache: TTLCache[int] = TTLCache(ttl_seconds=10)
    assert cache.get("missing") is None
    cache.set("k", 1)
    assert cache.get("k") == 1
    assert (cache.hits, cache.misses) == (1, 1)


def test_evicts_oldest_entry_when_full() -> None:
    cache: TTLCache[int] = TTLCache(ttl_seconds=10, max_entries=2)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.set("c", 3)

    assert cache.get("a") is None
    assert cache.get("b") == 2
    assert cache.get("c") == 3


def test_expired_entries_are_purged_before_evicting_live_ones() -> None:
    clock = Clock()
    cache: TTLCache[int] = TTLCache(ttl_seconds=10, max_entries=2, time_func=clock)
    cache.set("old", 1)
    clock.now += 11
    cache.set("fresh", 2)
    cache.set("new", 3)

    assert cache.get("fresh") == 2
    assert cache.get("new") == 3


def test_overwriting_a_key_refreshes_value_and_ttl() -> None:
    clock = Clock()
    cache: TTLCache[int] = TTLCache(ttl_seconds=10, time_func=clock)
    cache.set("k", 1)
    clock.now += 8
    cache.set("k", 2)
    clock.now += 8

    assert cache.get("k") == 2


def test_zero_ttl_disables_caching() -> None:
    cache: TTLCache[int] = TTLCache(ttl_seconds=0)
    cache.set("k", 1)
    assert cache.get("k") is None
