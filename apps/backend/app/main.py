from fastapi import FastAPI, Depends, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse

from app.api import auth, documents, queries, sessions, streaming
from app.core.settings import settings
from app.services.session_manager import session_manager
from app.services.task_queue import ingest_queue
from app.services import documents as document_services
from app.core.db import init_db
from app.middleware.security import SecurityHeadersMiddleware


app = FastAPI(title="DocQuery AI", version="0.1.0")

if settings.https_enabled:
    app.add_middleware(HTTPSRedirectMiddleware)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=settings.allowed_hosts + ["*"] if not settings.allowed_hosts else settings.allowed_hosts,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(SecurityHeadersMiddleware)

@app.on_event("startup")
async def startup_event() -> None:
    await init_db()
    await session_manager.start()
    # Start ingest queue worker; handler uses storage to fetch bytes and run ingestion + summarization.
    await ingest_queue.start(document_services.document_service.ingest_from_storage)


@app.on_event("shutdown")
async def shutdown_event() -> None:
    await session_manager.stop()
    await ingest_queue.stop()


@app.websocket("/ws/sessions/{session_id}")
async def session_ws(websocket: WebSocket, session_id: str, token: str | None = None) -> None:
    await session_manager.connect(websocket, session_id, token)
    try:
        while True:
            data = await websocket.receive_text()
            await session_manager.broadcast(session_id, data)
    except WebSocketDisconnect:
        await session_manager.disconnect(websocket, session_id)


@app.get("/healthz")
async def healthcheck() -> JSONResponse:
    return JSONResponse({"status": "ok"})


app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(documents.router, prefix="/api/documents", tags=["documents"])
app.include_router(queries.router, prefix="/api/queries", tags=["queries"])
app.include_router(streaming.router, prefix="/api/queries", tags=["queries"])
app.include_router(sessions.router, prefix="/api/sessions", tags=["sessions"])
