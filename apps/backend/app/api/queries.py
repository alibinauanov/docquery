import json
import time
from collections import defaultdict, deque
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.agents.pipeline import orchestrator
from app.services.session_manager import session_manager
from app.services.sessions import session_service
from app.schemas.auth import SessionUser
from app.schemas.documents import QueryRequest, QueryResponse
from app.schemas.sessions import MessageCreate
from app.core.settings import settings
from app.core.db import get_session


router = APIRouter()
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
_WINDOW_SECONDS = 60
_MAX_REQUESTS = 30


def _sanitize(text: str) -> str:
    cleaned = "".join(ch for ch in text.strip() if ord(ch) >= 32 or ch in {"\n", "\r", "\t"})
    return cleaned[: settings.question_max_chars]


@router.post("/", response_model=QueryResponse)
@router.post("", response_model=QueryResponse, include_in_schema=False)
async def run_query(
    payload: QueryRequest,
    current_user: SessionUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> QueryResponse:
    now = time.time()
    bucket = _RATE_BUCKETS[current_user.id]
    while bucket and now - bucket[0] > _WINDOW_SECONDS:
        bucket.popleft()
    if len(bucket) >= _MAX_REQUESTS:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Rate limit exceeded")
    bucket.append(now)

    async def emit_event(event: dict) -> None:
        if not payload.session_id:
            return
        message = {
            "chatId": payload.session_id,
            "role": "assistant",
            "type": event.get("type"),
            "content": event.get("answer") or event.get("summary") or event.get("analysis") or "",
            "trace": event,
        }
        try:
            await session_manager.broadcast(payload.session_id, json.dumps(message))
        except HTTPException:
            # Ignore broadcast errors to not break the HTTP response
            pass

    question = _sanitize(payload.question)
    result = await orchestrator.query(
        question,
        payload.document_ids,
        top_k=payload.top_k or 5,
        on_event=emit_event,
        use_adk=payload.use_adk,
    )
    
    # Persist messages to database if session_id provided
    if payload.session_id:
        try:
            # Check if user has access to session
            has_access = await session_service.has_access(db, payload.session_id, current_user.id)
            if has_access:
                # Save user question
                user_msg = MessageCreate(role="user", content=question, ts=int(now * 1000))
                try:
                    await session_service.add_message(db, payload.session_id, current_user.id, user_msg)
                except ValueError:
                    pass  # Skip if duplicate or invalid
                
                # Save assistant response
                answer_content = result.answer if isinstance(result.answer, str) else json.dumps(result.answer)
                assistant_msg = MessageCreate(
                    role="assistant",
                    content=answer_content,
                    ts=int(time.time() * 1000)
                )
                try:
                    await session_service.add_message(db, payload.session_id, current_user.id, assistant_msg)
                except ValueError:
                    pass  # Skip if duplicate or invalid
        except PermissionError:
            # User doesn't have access - that's ok, just don't save
            pass
        except Exception as e:
            # Log but don't fail the request if message persistence fails
            import traceback
            print(f"Failed to persist messages: {e}")
            print(traceback.format_exc())
    
    return QueryResponse(answer=result.answer, citations=result.citations, summary=result.summary, agent_trace=result.trace)
