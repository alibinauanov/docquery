import asyncio
import time
from collections import OrderedDict
from typing import Any, Hashable


class TTLCache:
    """
    Lightweight TTL cache with async lock for concurrent access.
    Stores up to `maxsize` items and evicts oldest on overflow or expiry.
    """

    def __init__(self, ttl_seconds: int = 300, maxsize: int = 256) -> None:
        self.ttl = ttl_seconds
        self.maxsize = maxsize
        self._store: OrderedDict[Hashable, tuple[float, Any]] = OrderedDict()
        self._lock = asyncio.Lock()

    def _evict_expired(self) -> None:
        now = time.time()
        keys_to_delete = [k for k, (ts, _) in self._store.items() if now - ts > self.ttl]
        for k in keys_to_delete:
            self._store.pop(k, None)

    async def get(self, key: Hashable) -> Any | None:
        async with self._lock:
            self._evict_expired()
            if key not in self._store:
                return None
            ts, value = self._store.pop(key)
            # Move to end to mark as recently used
            self._store[key] = (ts, value)
            return value

    async def set(self, key: Hashable, value: Any) -> None:
        async with self._lock:
            self._evict_expired()
            if key in self._store:
                self._store.pop(key)
            self._store[key] = (time.time(), value)
            if len(self._store) > self.maxsize:
                self._store.popitem(last=False)
