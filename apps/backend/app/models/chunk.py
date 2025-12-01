import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, String, Integer, ForeignKey, Text
from sqlalchemy.orm import relationship

from app.core.db import Base


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    document_id = Column(String, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    vector_id = Column(String, nullable=False, unique=True, index=True)
    chunk_idx = Column(Integer, nullable=False)
    text = Column(Text, nullable=False)
    page = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    document = relationship("Document", back_populates="chunks", lazy="selectin")
