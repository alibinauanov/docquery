import json
import asyncio
from typing import AsyncIterator
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from app.api.auth import get_current_user
from app.agents.pipeline import orchestrator
from app.schemas.auth import SessionUser
from app.schemas.documents import QueryRequest
from app.core.settings import settings


router = APIRouter()


def _sanitize(text: str) -> str:
    cleaned = "".join(ch for ch in text.strip() if ord(ch) >= 32 or ch in {"\n", "\r", "\t"})
    return cleaned[: settings.question_max_chars]


async def stream_query_events(
    question: str,
    document_ids: list[str],
    top_k: int,
    use_adk: bool | None,
) -> AsyncIterator[str]:
    """
    Stream agent events as Server-Sent Events (SSE).
    """
    event_queue: asyncio.Queue = asyncio.Queue()
    
    async def emit_event(event: dict) -> None:
        await event_queue.put(event)
    
    # Start orchestrator in background
    async def run_orchestrator():
        try:
            result = await orchestrator.query(
                question,
                document_ids,
                top_k=top_k,
                on_event=emit_event,
                use_adk=use_adk,
            )
            await event_queue.put({"type": "final", "result": result})
        except Exception as exc:
            await event_queue.put({"type": "error", "error": str(exc)})
        finally:
            await event_queue.put(None)  # Signal completion
    
    task = asyncio.create_task(run_orchestrator())
    
    try:
        while True:
            event = await event_queue.get()
            if event is None:
                break
            
            if event.get("type") == "final":
                result = event["result"]
                yield f"event: final\ndata: {json.dumps({'answer': result.answer, 'citations': result.citations, 'summary': result.summary, 'trace': result.trace})}\n\n"
            elif event.get("type") == "error":
                yield f"event: error\ndata: {json.dumps({'error': event['error']})}\n\n"
            else:
                # Stream intermediate events
                yield f"event: {event.get('type', 'update')}\ndata: {json.dumps(event)}\n\n"
            
            await asyncio.sleep(0.01)  # Small delay to prevent overwhelming
    finally:
        if not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


@router.post("/stream")
async def stream_query(
    payload: QueryRequest,
    current_user: SessionUser = Depends(get_current_user),
) -> StreamingResponse:
    """
    Stream query responses using Server-Sent Events (SSE).
    Client should handle EventSource API on frontend.
    """
    question = _sanitize(payload.question)
    
    return StreamingResponse(
        stream_query_events(
            question,
            payload.document_ids,
            top_k=payload.top_k or 5,
            use_adk=payload.use_adk,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        },
    )
