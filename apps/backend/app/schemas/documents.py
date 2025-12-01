from datetime import datetime
from pydantic import BaseModel


class DocumentMetadata(BaseModel):
    id: str
    name: str
    size: int
    content_type: str
    owner_id: str
    shared_with: list[str] = []
    created_at: datetime


class DocumentCreateResponse(BaseModel):
    document: DocumentMetadata
    presigned_url: dict


class QueryRequest(BaseModel):
    question: str
    session_id: str
    document_ids: list[str]
    top_k: int | None = 5
    use_adk: bool | None = None


class QueryResponse(BaseModel):
    answer: str
    citations: list[str] = []
    summary: str | None = None
    agent_trace: dict | None = None


class DocumentSearchResult(BaseModel):
    document: DocumentMetadata
    snippet: str | None = None
    score: float | None = None
