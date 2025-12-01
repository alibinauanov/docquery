from datetime import datetime
from pydantic import BaseModel


class SessionCreate(BaseModel):
    title: str | None = None


class SessionInviteRequest(BaseModel):
    user_ids: list[str]


class MessageCreate(BaseModel):
    role: str  # 'user' or 'assistant'
    content: str
    ts: int  # timestamp in milliseconds


class MessageResponse(BaseModel):
    id: str
    session_id: str
    role: str
    content: str
    ts: int
    created_at: datetime


class SessionMetadata(BaseModel):
    id: str
    title: str
    owner_id: str
    participants: list[str]
    created_at: datetime


class SessionDetail(SessionMetadata):
    messages: list[MessageResponse] = []
