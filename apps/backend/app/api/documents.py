from typing import List
from fastapi import APIRouter, Depends, File, UploadFile, HTTPException, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.schemas.auth import SessionUser
from app.schemas.documents import DocumentMetadata, DocumentCreateResponse, DocumentSearchResult
from app.services.documents import document_service
from app.services.task_queue import ingest_queue
from app.core.db import get_session
from app.core.settings import settings


router = APIRouter()


@router.get("/", response_model=List[DocumentMetadata])
@router.get("", response_model=List[DocumentMetadata], include_in_schema=False)
async def list_documents(
    current_user: SessionUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> List[DocumentMetadata]:
    return await document_service.list_for_user(session, current_user.id)


@router.post("/upload", response_model=DocumentCreateResponse)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_user: SessionUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> DocumentCreateResponse:
    if file.content_type not in {"application/pdf"}:
        raise HTTPException(status_code=400, detail="Only PDF uploads are supported")
    metadata, presigned, raw_bytes = await document_service.create(session, file, owner_id=current_user.id, ingest_sync=True)
    return DocumentCreateResponse(document=metadata, presigned_url=presigned)


@router.delete("/{document_id}")
async def delete_document(
    document_id: str,
    current_user: SessionUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    await document_service.delete(session, document_id, current_user.id)
    return {"status": "deleted"}


@router.post("/{document_id}/share")
async def share_document(
    document_id: str,
    user_ids: List[str],
    current_user: SessionUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> DocumentMetadata:
    doc = await document_service.share(session, document_id, user_ids, owner_id=current_user.id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.get("/search", response_model=List[DocumentSearchResult])
async def search_documents(
    q: str = Query(..., min_length=2, description="Search query"),
    top_k: int = Query(5, ge=1, le=20),
    doc_ids: List[str] | None = Query(None),
    current_user: SessionUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> List[DocumentSearchResult]:
    sanitized = "".join(ch for ch in q.strip() if ord(ch) >= 32 or ch in {"\n", "\r", "\t"})
    if settings.question_max_chars:
        sanitized = sanitized[: settings.question_max_chars]
    return await document_service.search(session, current_user.id, sanitized, top_k=top_k, filter_doc_ids=doc_ids or None)
