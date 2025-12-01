from typing import Iterable, List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.session import ChatSession, SessionParticipant
from app.models.message import ChatMessage
from app.schemas.sessions import SessionMetadata, SessionDetail, MessageCreate, MessageResponse


class SessionService:
    async def create(self, db: AsyncSession, owner_id: str, title: str | None = None) -> SessionMetadata:
        chat = ChatSession(title=title or "Новая сессия", owner_id=owner_id)
        db.add(chat)
        await db.commit()
        await db.refresh(chat)
        await self._ensure_participant(db, chat.id, owner_id, invited_by=owner_id)
        return SessionMetadata(
            id=chat.id,
            title=chat.title,
            owner_id=chat.owner_id,
            participants=[owner_id],
            created_at=chat.created_at,
        )

    async def list_for_user(self, db: AsyncSession, user_id: str) -> List[SessionMetadata]:
        stmt = (
            select(ChatSession)
            .where(
                (ChatSession.owner_id == user_id)
                | (ChatSession.id.in_(select(SessionParticipant.session_id).where(SessionParticipant.user_id == user_id)))
            )
            .order_by(ChatSession.created_at.desc())
        )
        res = await db.execute(stmt)
        rows = res.scalars().unique().all()
        metadata: list[SessionMetadata] = []
        for chat in rows:
            participants = [p.user_id for p in chat.participants]
            if chat.owner_id not in participants:
                participants.append(chat.owner_id)
            metadata.append(
                SessionMetadata(
                    id=chat.id,
                    title=chat.title,
                    owner_id=chat.owner_id,
                    participants=participants,
                    created_at=chat.created_at,
                )
            )
        return metadata

    async def invite(self, db: AsyncSession, session_id: str, user_ids: Iterable[str], invited_by: str) -> SessionMetadata:
        chat = (await db.execute(select(ChatSession).where(ChatSession.id == session_id))).scalar_one_or_none()
        if not chat:
            raise ValueError("Session not found")
        participants = {p.user_id for p in chat.participants}
        for uid in user_ids:
            if uid not in participants:
                db.add(SessionParticipant(session_id=session_id, user_id=uid, invited_by=invited_by))
                participants.add(uid)
        await db.commit()
        await db.refresh(chat)
        participants = [p.user_id for p in chat.participants]
        if chat.owner_id not in participants:
            participants.append(chat.owner_id)
        return SessionMetadata(
            id=chat.id,
            title=chat.title,
            owner_id=chat.owner_id,
            participants=participants,
            created_at=chat.created_at,
        )

    async def has_access(self, db: AsyncSession, session_id: str, user_id: str) -> bool:
        owner_stmt = select(ChatSession.id).where(ChatSession.id == session_id, ChatSession.owner_id == user_id)
        if (await db.execute(owner_stmt)).scalar_one_or_none():
            return True
        participant_stmt = select(SessionParticipant.id).where(
            SessionParticipant.session_id == session_id, SessionParticipant.user_id == user_id
        )
        return (await db.execute(participant_stmt)).scalar_one_or_none() is not None

    async def _ensure_participant(self, db: AsyncSession, session_id: str, user_id: str, invited_by: str | None) -> None:
        exists = await db.execute(
            select(SessionParticipant.id).where(
                SessionParticipant.session_id == session_id, SessionParticipant.user_id == user_id
            )
        )
        if exists.scalar_one_or_none():
            return
        db.add(SessionParticipant(session_id=session_id, user_id=user_id, invited_by=invited_by))
        await db.commit()

    async def delete(self, db: AsyncSession, session_id: str, user_id: str) -> None:
        chat = (await db.execute(select(ChatSession).where(ChatSession.id == session_id))).scalar_one_or_none()
        if not chat:
            raise ValueError("Session not found")
        allowed = await self.has_access(db, session_id, user_id)
        if not allowed:
            raise PermissionError("Forbidden")
        await db.delete(chat)
        await db.commit()

    async def get_session_with_messages(self, db: AsyncSession, session_id: str, user_id: str) -> SessionDetail | None:
        chat = (await db.execute(select(ChatSession).where(ChatSession.id == session_id))).scalar_one_or_none()
        if not chat:
            return None
        allowed = await self.has_access(db, session_id, user_id)
        if not allowed:
            return None
        
        participants = [p.user_id for p in chat.participants]
        if chat.owner_id not in participants:
            participants.append(chat.owner_id)
        
        messages = [
            MessageResponse(
                id=msg.id,
                session_id=msg.session_id,
                role=msg.role,
                content=msg.content,
                ts=msg.ts,
                created_at=msg.created_at,
            )
            for msg in chat.messages
        ]
        
        return SessionDetail(
            id=chat.id,
            title=chat.title,
            owner_id=chat.owner_id,
            participants=participants,
            created_at=chat.created_at,
            messages=sorted(messages, key=lambda m: m.ts),
        )

    async def add_message(self, db: AsyncSession, session_id: str, user_id: str, message: MessageCreate) -> MessageResponse:
        # Check access
        allowed = await self.has_access(db, session_id, user_id)
        if not allowed:
            raise PermissionError("Forbidden")
        
        # Validate content
        if not message.content or not message.content.strip():
            raise ValueError("Message content cannot be empty")
        
        # Check for recent duplicate messages (within 1 second with same content)
        recent_stmt = select(ChatMessage).where(
            ChatMessage.session_id == session_id,
            ChatMessage.role == message.role,
            ChatMessage.content == message.content,
            ChatMessage.ts >= message.ts - 1000,
            ChatMessage.ts <= message.ts + 1000,
        ).limit(1)
        existing = (await db.execute(recent_stmt)).scalar_one_or_none()
        if existing:
            # Return existing message instead of creating duplicate
            return MessageResponse(
                id=existing.id,
                session_id=existing.session_id,
                role=existing.role,
                content=existing.content,
                ts=existing.ts,
                created_at=existing.created_at,
            )
        
        msg = ChatMessage(
            session_id=session_id,
            role=message.role,
            content=message.content[:10000],  # Limit content length
            ts=message.ts,
        )
        db.add(msg)
        await db.commit()
        await db.refresh(msg)
        
        return MessageResponse(
            id=msg.id,
            session_id=msg.session_id,
            role=msg.role,
            content=msg.content,
            ts=msg.ts,
            created_at=msg.created_at,
        )


session_service = SessionService()
