import asyncio
import json
from typing import Any, Callable, Awaitable

from app.core.settings import settings


IngestHandler = Callable[[dict[str, Any]], Awaitable[None]]


class IngestQueue:
    """
    Minimal Redis-backed ingest queue with in-memory fallback.
    Designed to offload heavy PDF parsing/embedding to a background consumer.
    """

    def __init__(self) -> None:
        self.enabled = bool(settings.redis_url)
        self.redis = None
        self._worker: asyncio.Task | None = None
        self._local_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._handler: IngestHandler | None = None

    async def start(self, handler: IngestHandler) -> None:
        """
        Initialize the queue and start a background consumer.
        If Redis is unavailable, falls back to an in-process asyncio.Queue.
        """
        self._handler = handler
        if not self.enabled:
            self._worker = asyncio.create_task(self._drain_local())
            return
        try:
            import redis.asyncio as aioredis  # type: ignore

            self.redis = aioredis.from_url(settings.redis_url, decode_responses=True)
            await self.redis.ping()
            self._worker = asyncio.create_task(self._consume())
        except Exception:
            # Fallback to local queue if Redis is not reachable
            self.redis = None
            self.enabled = False
            self._worker = asyncio.create_task(self._drain_local())

    async def stop(self) -> None:
        if self._worker:
            self._worker.cancel()
            try:
                await self._worker
            except asyncio.CancelledError:
                pass
        if self.redis:
            try:
                await self.redis.close()
            except Exception:
                pass
        self._worker = None
        self.redis = None

    async def enqueue_ingest(self, document_id: str, object_key: str) -> None:
        payload = {"document_id": document_id, "object_key": object_key}
        if self.redis:
            await self.redis.rpush("docquery:ingest", json.dumps(payload))
            return
        await self._local_queue.put(payload)

    async def _consume(self) -> None:
        assert self._handler
        while True:
            try:
                job = await self.redis.blpop("docquery:ingest", timeout=5) if self.redis else None
                if not job:
                    continue
                _, payload = job
                data = json.loads(payload)
                await self._handler(data)
            except asyncio.CancelledError:
                raise
            except Exception:
                # Swallow to keep the worker alive; prod setups should add logging/metrics.
                await asyncio.sleep(1)

    async def _drain_local(self) -> None:
        assert self._handler
        while True:
            try:
                data = await self._local_queue.get()
                await self._handler(data)
            except asyncio.CancelledError:
                raise
            except Exception:
                await asyncio.sleep(0.5)


ingest_queue = IngestQueue()
