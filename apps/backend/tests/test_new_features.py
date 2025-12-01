import asyncio
import os
from io import BytesIO
from typing import Any

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.datastructures import UploadFile

from app.core.db import Base
from app.core.settings import settings
from app.services.documents import DocumentService
from app.services.task_queue import IngestQueue
from app.services.session_manager import SessionManager

# Ensure LLM clients initialize in tests without external keys
os.environ.setdefault("GEMINI_API_KEY", "dummy")
os.environ.setdefault("GOOGLE_API_KEY", "dummy")

from app.agents.pipeline import AgentOrchestrator


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_upload_rejects_large_file(monkeypatch, db_session):
    service = DocumentService()
    original = settings.upload_max_mb
    monkeypatch.setattr(settings, "upload_max_mb", 1)
    big_bytes = b"x" * (settings.upload_max_mb * 1024 * 1024 + 10)
    upload = UploadFile(filename="big.pdf", file=BytesIO(big_bytes))
    with pytest.raises(HTTPException) as exc:
        await service.create(db_session, upload, owner_id="u1", ingest_sync=False)
    assert exc.value.status_code == 413
    monkeypatch.setattr(settings, "upload_max_mb", original)


@pytest.mark.asyncio
async def test_ingest_queue_local_fallback(monkeypatch):
    monkeypatch.setattr(settings, "redis_url", None)
    calls: list[dict[str, Any]] = []

    async def handler(payload: dict[str, Any]) -> None:
        calls.append(payload)

    queue = IngestQueue()
    await queue.start(handler)
    await queue.enqueue_ingest("doc1", "obj1")
    await asyncio.sleep(0.05)
    await queue.stop()
    assert calls and calls[0]["document_id"] == "doc1" and calls[0]["object_key"] == "obj1"


class DummyWS:
    def __init__(self) -> None:
        self.sent: list[str] = []

    async def accept(self) -> None:
        return None

    async def send_text(self, message: str) -> None:
        self.sent.append(message)

    async def close(self) -> None:
        return None


@pytest.mark.asyncio
async def test_session_manager_in_memory_broadcast(monkeypatch):
    monkeypatch.setattr(settings, "redis_url", None)
    manager = SessionManager()
    ws = DummyWS()
    manager.active_connections["s1"].add(ws)  # type: ignore[arg-type]
    await manager.broadcast("s1", "hello")
    assert ws.sent == ["hello"]
    assert "hello" in list(manager.local_history["s1"])


@pytest.mark.asyncio
async def test_agent_orchestrator_fallback_events(monkeypatch):
    orch = AgentOrchestrator()
    events: list[str] = []

    async def on_event(ev: dict) -> None:
        events.append(ev.get("type"))

    # Force ADK path to error, then verify fallback executed
    orch.adk.enabled = True

    async def fake_adk_run(*args, **kwargs):
        raise RuntimeError("adk fail")

    orch.adk.run = fake_adk_run  # type: ignore[assignment]

    async def fake_retriever_run(*args, **kwargs):
        return {"answer": "local", "context": ["ctx"], "chunks": []}

    async def fake_analysis_run(*args, **kwargs):
        return {"entities": ["A"], "tables": ["T"], "reasoning": "ok"}

    async def fake_summarizer_run(*args, **kwargs):
        return {"summary": "sum"}

    orch.retriever.run = fake_retriever_run  # type: ignore[assignment]
    orch.analysis.run = fake_analysis_run  # type: ignore[assignment]
    orch.summarizer.run = fake_summarizer_run  # type: ignore[assignment]

    result = await orch.query("q", ["d1"], on_event=on_event, use_adk=True)
    assert result.answer == "local"
    assert result.trace.get("analysis", {}).get("entities") == ["A"]
    assert "adk_error" in events and "final" in events
