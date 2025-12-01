import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, String, ForeignKey, Text, Integer
from sqlalchemy.orm import relationship

from app.core.db import Base


class ChatMessage(Base):
    """
    Individual message in a chat session.
    """

    __tablename__ = "chat_messages"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id = Column(String, ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String, nullable=False)  # 'user' or 'assistant'
    content = Column(Text, nullable=False)
    ts = Column(Integer, nullable=False)  # timestamp in milliseconds
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    session = relationship("ChatSession", back_populates="messages", lazy="selectin")
