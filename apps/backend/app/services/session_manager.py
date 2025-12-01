import asyncio
from collections import defaultdict, deque
from typing import Dict, Set
from fastapi import WebSocket, HTTPException, status
from sqlalchemy import select

from app.services.auth import decode_jwt
from app.core.db import SessionLocal
from app.services.sessions import session_service
from app.models.session import ChatSession
from app.core.settings import settings


class SessionManager:
    def __init__(self) -> None:
        self.active_connections: Dict[str, Set[WebSocket]] = defaultdict(set)
        self.redis = None
        self.subscribers: Dict[str, asyncio.Task] = {}
        self.local_history: Dict[str, deque[str]] = defaultdict(lambda: deque(maxlen=200))
        self.max_history = 200

    async def start(self) -> None:
        if not settings.redis_url:
            return
        try:
            import redis.asyncio as aioredis  # type: ignore

            self.redis = aioredis.from_url(settings.redis_url, decode_responses=True)
            await self.redis.ping()
        except Exception:
            self.redis = None

    async def stop(self) -> None:
        for session_id, connections in self.active_connections.items():
            for ws in connections:
                await ws.close()
        self.active_connections.clear()
        for task in self.subscribers.values():
            task.cancel()
        for task in self.subscribers.values():
            try:
                await task
            except asyncio.CancelledError:
                pass
        self.subscribers.clear()
        if self.redis:
            try:
                await self.redis.close()
            except Exception:
                pass
            self.redis = None

    async def connect(self, websocket: WebSocket, session_id: str, token: str | None) -> None:
        await websocket.accept()
        user = decode_jwt(token) if token else None
        if user:
            await self._ensure_access(session_id, user.id)
        else:
            # If the session is known, require auth
            if await self._session_exists(session_id):
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
        self.active_connections[session_id].add(websocket)
        if self.redis:
            await self._ensure_subscription(session_id)
            await self._replay_history(session_id, websocket)
        else:
            # Local-only fallback
            for msg in list(self.local_history.get(session_id, [])):
                await websocket.send_text(msg)

    async def disconnect(self, websocket: WebSocket, session_id: str) -> None:
        connections = self.active_connections.get(session_id)
        if connections and websocket in connections:
            connections.remove(websocket)

    async def broadcast(self, session_id: str, message: str) -> None:
        if self.redis:
            await self._publish(session_id, message)
            return
        # Fallback to in-memory broadcast
        connections = self.active_connections.get(session_id, set())
        if not connections:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
        self._persist_local(session_id, message)
        for ws in connections:
            await ws.send_text(message)

    async def _ensure_access(self, session_id: str, user_id: str) -> None:
        """
        Prevent users from joining sessions they are not invited to.
        """
        async with SessionLocal() as db:
            allowed = await session_service.has_access(db, session_id, user_id)
            if not allowed:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied for session")

    async def _session_exists(self, session_id: str) -> bool:
        async with SessionLocal() as db:
            res = await db.execute(select(ChatSession.id).where(ChatSession.id == session_id))
            return res.scalar_one_or_none() is not None

    async def _ensure_subscription(self, session_id: str) -> None:
        if session_id in self.subscribers or not self.redis:
            return

        async def _listen() -> None:
            pubsub = self.redis.pubsub()
            await pubsub.subscribe(self._channel(session_id))
            try:
                async for message in pubsub.listen():
                    if message is None:
                        continue
                    if message.get("type") != "message":
                        continue
                    payload = message.get("data")
                    if payload is None:
                        continue
                    # Broadcast to local connections only; sender receives through pubsub too.
                    connections = self.active_connections.get(session_id, set())
                    for ws in connections:
                        try:
                            await ws.send_text(payload)
                        except Exception:
                            continue
            except asyncio.CancelledError:
                await pubsub.unsubscribe(self._channel(session_id))
                raise

        task = asyncio.create_task(_listen())
        self.subscribers[session_id] = task

    async def _publish(self, session_id: str, message: str) -> None:
        if not self.redis:
            return
        await self.redis.publish(self._channel(session_id), message)
        await self.redis.rpush(self._history_key(session_id), message)
        await self.redis.ltrim(self._history_key(session_id), -self.max_history, -1)

    async def _replay_history(self, session_id: str, websocket: WebSocket) -> None:
        if not self.redis:
            return
        try:
            history = await self.redis.lrange(self._history_key(session_id), -self.max_history, -1)
            for msg in history:
                await websocket.send_text(msg)
        except Exception:
            return

    def _persist_local(self, session_id: str, message: str) -> None:
        self.local_history[session_id].append(message)

    def _channel(self, session_id: str) -> str:
        return f"docquery:session:{session_id}:pubsub"

    def _history_key(self, session_id: str) -> str:
        return f"docquery:session:{session_id}:history"


# Shared instance used across the application for WebSocket coordination
session_manager = SessionManager()
