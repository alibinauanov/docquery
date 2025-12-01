from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.schemas.auth import SessionUser
from app.schemas.sessions import SessionCreate, SessionDetail, SessionInviteRequest, SessionMetadata, MessageCreate
from app.services.sessions import session_service
from app.core.db import get_session


router = APIRouter()


@router.get("/", response_model=List[SessionMetadata])
@router.get("", response_model=List[SessionMetadata], include_in_schema=False)
async def list_sessions(
    current_user: SessionUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> List[SessionMetadata]:
    return await session_service.list_for_user(db, current_user.id)


@router.post("/", response_model=SessionDetail)
@router.post("", response_model=SessionDetail, include_in_schema=False)
async def create_session(
    payload: SessionCreate,
    current_user: SessionUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> SessionDetail:
    return await session_service.create(db, current_user.id, title=payload.title)


@router.post("/{session_id}/invite", response_model=SessionDetail)
async def invite_participants(
    session_id: str,
    payload: SessionInviteRequest,
    current_user: SessionUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> SessionDetail:
    try:
        return await session_service.invite(db, session_id, payload.user_ids, invited_by=current_user.id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: str,
    current_user: SessionUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> None:
    try:
        await session_service.delete(db, session_id, current_user.id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    except PermissionError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed to delete this session")


@router.get("/{session_id}", response_model=SessionDetail)
async def get_session(
    session_id: str,
    current_user: SessionUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> SessionDetail:
    result = await session_service.get_session_with_messages(db, session_id, current_user.id)
    if not result:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found or access denied")
    return result


@router.post("/{session_id}/messages", response_model=SessionDetail, status_code=status.HTTP_201_CREATED)
async def add_message(
    session_id: str,
    payload: MessageCreate,
    current_user: SessionUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> SessionDetail:
    try:
        await session_service.add_message(db, session_id, current_user.id, payload)
        result = await session_service.get_session_with_messages(db, session_id, current_user.id)
        if not result:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
        return result
    except PermissionError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
