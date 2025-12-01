import io
from datetime import datetime
from typing import Iterable

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from pypdf import PdfReader

from app.models.document import Document, DocumentShare
from app.models.chunk import DocumentChunk
from app.schemas.documents import DocumentMetadata, DocumentSearchResult
from app.services.storage import storage
from app.services.embeddings import embedding_client
from app.services.vector_store import vector_store
from app.services.cache import TTLCache
from app.core.db import SessionLocal
from app.core.settings import settings


class DocumentService:
    def __init__(self) -> None:
        self.search_cache = TTLCache(ttl_seconds=settings.cache_ttl_seconds, maxsize=256)

    async def create(
        self, session: AsyncSession, file: UploadFile, owner_id: str, ingest_sync: bool = True
    ) -> tuple[DocumentMetadata, dict, bytes]:
        content_type = file.content_type or "application/pdf"
        file_bytes = await file.read()
        size = len(file_bytes)
        max_bytes = settings.upload_max_mb * 1024 * 1024
        if max_bytes and size > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File too large. Max {settings.upload_max_mb} MB",
            )

        doc = Document(
            name=file.filename,
            size=size,
            content_type=content_type,
            owner_id=owner_id,
            created_at=datetime.utcnow(),
        )
        session.add(doc)
        await session.commit()
        await session.refresh(doc)

        object_key = storage.object_key(doc.id, file.filename)
        storage.upload_bytes(file_bytes, object_key, content_type)
        download_url = storage.presign_download(object_key)

        if ingest_sync:
            await self._ingest_document(session, doc, file_bytes)

        metadata = DocumentMetadata(
            id=doc.id,
            name=doc.name,
            size=doc.size,
            content_type=doc.content_type,
            owner_id=doc.owner_id,
            shared_with=[],
            created_at=doc.created_at,
        )
        return metadata, {"download_url": download_url, "object_key": object_key}, file_bytes

    async def ingest_document(self, document_id: str, file_bytes: bytes) -> None:
        """
        Background-friendly ingestion that opens its own DB session.
        """
        async with SessionLocal() as session:
            doc = (await session.execute(select(Document).where(Document.id == document_id))).scalar_one_or_none()
            if not doc:
                return
            await self._ingest_document(session, doc, file_bytes)
            await self._auto_summarize(document_id)

    async def ingest_from_storage(self, document_id: str, object_key: str) -> None:
        """
        Fetch bytes from storage and ingest. Used by Redis worker to avoid keeping uploads in memory.
        """
        try:
            file_bytes = storage.download_bytes(object_key)
        except Exception:
            file_bytes = None
        if not file_bytes:
            return
        await self.ingest_document(document_id, file_bytes)

    async def list_for_user(self, session: AsyncSession, user_id: str) -> list[DocumentMetadata]:
        stmt = (
            select(Document)
            .options(selectinload(Document.shares))
            .where(
                (Document.owner_id == user_id)
                | (Document.id.in_(select(DocumentShare.document_id).where(DocumentShare.shared_with == user_id)))
            )
            .order_by(Document.created_at.desc())
        )
        result = await session.execute(stmt)
        docs = result.scalars().unique().all()
        return [
            DocumentMetadata(
                id=d.id,
                name=d.name,
                size=d.size,
                content_type=d.content_type,
                owner_id=d.owner_id,
                shared_with=[s.shared_with for s in d.shares],
                created_at=d.created_at,
            )
            for d in docs
        ]

    async def delete(self, session: AsyncSession, doc_id: str, user_id: str) -> None:
        stmt = select(Document).options(selectinload(Document.chunks)).where(Document.id == doc_id)
        doc = (await session.execute(stmt)).scalar_one_or_none()
        if not doc or doc.owner_id != user_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        # Delete vectors
        chunk_ids = [c.vector_id for c in doc.chunks]
        if chunk_ids:
            vector_store.delete(chunk_ids)
        await session.delete(doc)
        await session.commit()

    async def share(self, session: AsyncSession, doc_id: str, user_ids: Iterable[str], owner_id: str) -> DocumentMetadata | None:
        doc = (
            await session.execute(
                select(Document).options(selectinload(Document.shares)).where(Document.id == doc_id)
            )
        ).scalar_one_or_none()
        if not doc or doc.owner_id != owner_id:
            return None
        existing = {s.shared_with for s in doc.shares}
        for uid in user_ids:
            if uid not in existing:
                session.add(DocumentShare(document_id=doc_id, shared_with=uid))
        await session.commit()
        await session.refresh(doc)
        return DocumentMetadata(
            id=doc.id,
            name=doc.name,
            size=doc.size,
            content_type=doc.content_type,
            owner_id=doc.owner_id,
            shared_with=[s.shared_with for s in doc.shares],
            created_at=doc.created_at,
        )

    async def search(
        self,
        session: AsyncSession,
        user_id: str,
        query: str,
        top_k: int = 5,
        filter_doc_ids: list[str] | None = None,
    ) -> list[DocumentSearchResult]:
        """
        Hybrid search: first narrow by access (owner/share), then vector similarity.
        """
        cache_key = (user_id, query, tuple(filter_doc_ids or []), top_k)
        cached = await self.search_cache.get(cache_key)
        if cached is not None:
            return cached

        allowed_stmt = (
            select(Document.id)
            .where(
                (Document.owner_id == user_id)
                | (Document.id.in_(select(DocumentShare.document_id).where(DocumentShare.shared_with == user_id)))
            )
            .order_by(Document.created_at.desc())
        )
        allowed_ids = [row[0] for row in (await session.execute(allowed_stmt)).all()]
        if filter_doc_ids:
            allowed_ids = [doc_id for doc_id in allowed_ids if doc_id in filter_doc_ids]
        if not allowed_ids:
            return []

        try:
            query_vector = embedding_client.embed_query(query)
        except Exception:
            return []
        matches = vector_store.query(query_vector, doc_ids=allowed_ids, top_k=top_k)
        if not matches:
            return []

        doc_map = {
            d.id: d
            for d in (
                await session.execute(select(Document).where(Document.id.in_([m["metadata"].get("doc_id") for m in matches])))
            )
            .scalars()
            .all()
        }
        results: list[DocumentSearchResult] = []
        for match in matches:
            meta = match.get("metadata") or {}
            doc_id = meta.get("doc_id")
            doc = doc_map.get(doc_id)
            if not doc:
                continue
            results.append(
                DocumentSearchResult(
                    document=DocumentMetadata(
                        id=doc.id,
                        name=doc.name,
                        size=doc.size,
                        content_type=doc.content_type,
                        owner_id=doc.owner_id,
                        shared_with=[],
                        created_at=doc.created_at,
                    ),
                    snippet=meta.get("text"),
                    score=match.get("score"),
                )
            )
        await self.search_cache.set(cache_key, results)
        return results

    async def _ingest_document(self, session: AsyncSession, doc: Document, file_bytes: bytes) -> None:
        # Ingest into vector store
        text = self._extract_text(file_bytes)
        chunks = self._chunk_text(text, chunk_size=800, chunk_overlap=200) if text else []
        max_chunks = 2000  # safeguard for very large PDFs
        if len(chunks) > max_chunks:
            chunks = chunks[:max_chunks]
        if not chunks:
            return
        vectors = []
        chunk_models: list[DocumentChunk] = []
        batch_size = 32
        idx = 0
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start : start + batch_size]
            try:
                embeddings = embedding_client.embed_documents(batch)
            except Exception:
                # If embeddings backend is unavailable, skip this batch gracefully.
                continue
            for offset, (chunk_text, emb) in enumerate(zip(batch, embeddings)):
                vector_id = f"{doc.id}:{idx}"
                vectors.append(
                    {
                        "id": vector_id,
                        "values": emb,
                        "metadata": {"doc_id": doc.id, "chunk_idx": idx, "text": chunk_text},
                    }
                )
                chunk_models.append(
                    DocumentChunk(
                        document_id=doc.id,
                        vector_id=vector_id,
                        chunk_idx=idx,
                        text=chunk_text,
                        page=None,
                    )
                )
                idx += 1
        if vectors:
            vector_store.upsert(vectors)
        if chunk_models:
            session.add_all(chunk_models)
            await session.commit()

    def _extract_text(self, file_bytes: bytes) -> str:
        # Primary: pypdf
        try:
            pdf = PdfReader(io.BytesIO(file_bytes))
            text = "\n".join(page.extract_text() or "" for page in pdf.pages)
            if text and text.strip():
                return text
        except Exception:
            pass
        # Fallback: pdfplumber (more robust on scanned/messy PDFs)
        try:
            import pdfplumber  # type: ignore

            with pdfplumber.open(io.BytesIO(file_bytes)) as pdfp:
                text = "\n".join(page.extract_text() or "" for page in pdfp.pages)
                return text or ""
        except Exception:
            return ""

    def _chunk_text(self, text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
        if not text:
            return []
        chunks: list[str] = []
        start = 0
        text_len = len(text)
        while start < text_len:
            end = min(start + chunk_size, text_len)
            chunks.append(text[start:end])
            if end == text_len:
                break
            start = end - chunk_overlap
        return chunks

    async def _auto_summarize(self, document_id: str) -> None:
        """
        Run async summarization after ingestion; ignore failures to keep pipeline robust.
        """
        try:
            from app.agents.pipeline import orchestrator
        except Exception:
            return
        try:
            await orchestrator.summarizer.run(document_id)
        except Exception:
            return


document_service = DocumentService()
