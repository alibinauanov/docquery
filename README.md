# DocQuery AI
Full‑stack, multi‑agent PDF question‑answering app (Next.js + FastAPI + Google ADK). Users sign in with Google, upload PDFs, and query them collaboratively in real time via orchestrated agents.

## Monorepo layout
- `apps/frontend` — Next.js (TypeScript, Tailwind, WebSockets).
- `apps/backend` — FastAPI, JWT auth, agent orchestration stubs, document APIs.
- `diagrams/architecture.mmd` — Mermaid architecture view.
- `docker-compose.yml` — Local stack (frontend, backend, Postgres, Redis, MinIO, Chroma).

## Quick start (Docker Compose)
```bash
cp .env.example .env  # optional; use to override defaults
docker-compose up --build
# frontend: http://localhost:3000, backend: http://localhost:8000/docs
```

### Environment (backend)
- `AUTH_SECRET` — JWT signing secret.
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` — OAuth credentials.
- `VERTEX_PROJECT`, `VERTEX_LOCATION` — for Gemini.
- `PINECONE_API_KEY` or `CHROMA_URL` — vector backend (local Chroma by default).
- `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET` — MinIO/S3 storage.

### Local dev without Docker
Backend:
```bash
cd apps/backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Frontend:
```bash
cd apps/frontend
npm install
npm run dev
```

### Data + storage
- Postgres URL defaults to `postgresql+asyncpg://docquery:docquery@db:5432/docquery` (docker-compose). Tables auto-create on startup for dev; use migrations in production.
- Documents are uploaded to S3/MinIO. MinIO (docker-compose) runs at `http://localhost:9000` with console `http://localhost:9001` (user `minio`, pass `minio123`). Create bucket `docquery` once.

## Deployment outline
- **Frontend (Vercel):** add environment `NEXT_PUBLIC_API_URL`, set build command `npm run build` and output `.next`. Configure domain, redirect `/api/*` to backend URL.
- **Backend (Render/Railway/GCP Cloud Run):** build from `apps/backend/Dockerfile`, expose `8000`, set env vars above, attach Postgres + Redis + MinIO/S3 and vector store (Chroma container, or managed Pinecone).
- **Storage:** MinIO for local/dev; swap for AWS S3/GCS in prod.
- **Vector store:** Local Chroma for dev; FAISS for offline mode; Pinecone/Vertex Matching Engine for managed scale.

## Architecture
```mermaid
%% view at diagrams/architecture.mmd
flowchart LR
    User["User (Google OAuth)"] --> Next["Next.js + Auth.js"]
    Next -- "JWT / fetch" --> API["FastAPI"]
    Next -- "WebSocket" --> WS["Session Manager"]
    API -- "Upload/PDF" --> S3["MinIO / S3"]
    API -- "Metadata" --> DB[(Postgres)]
    API --> Chroma["Chroma/FAISS/Pinecone"]
    API --> Agents["Google ADK Orchestrator"]
    Agents --> RAG["Retriever Agent (LangChain RAG)"]
    Agents --> Analyze["Analysis Agent (Pydantic AI)"]
    Agents --> Summ["Summarization Agent"]
    RAG --> Chroma
    RAG --> Gemini["Vertex AI / Gemini"]
    Analyze --> Gemini
    Summ --> Gemini
    WS -->|"broadcast"| Next
```

## Agent flow
1) Upload PDF → stored in S3/MinIO → text/embeddings generated; embeddings pushed to Chroma/FAISS/Pinecone.  
2) Query → FastAPI `/api/queries` → ADK orchestrator → Retriever agent (LangChain RAG) → Analysis agent (Pydantic AI structured extraction) → optional summarizer for auto‑summaries.  
3) Responses + traces returned; WebSocket channel broadcasts session updates for shared workspaces.

## Features

### Authentication & Multi-user
- Google OAuth via NextAuth.js with JWT token exchange
- Session management with collaborative workspaces
- User invitation system for shared document sessions
- Real-time WebSocket broadcasting for multi-user collaboration

### Document Management
- Multi-PDF upload with validation (20MB limit)
- List/metadata/search by content or metadata
- Text/image extraction from PDFs (pypdf + pdfplumber)
- Agent-based processing:
  - **Retriever Agent (LangChain)**: RAG setup with chunking, embeddings, vector storage
  - **Analysis Agent (Pydantic AI)**: Structured entity/table extraction
  - **Summarization Agent**: Auto-summarization on upload
- Document sharing and deletion with vector store updates

### Multi-Agent Pipeline
- **Google ADK Orchestrator**: Dialogflow CX integration for agent coordination
- **Retriever Agent**: LangChain RAG chain for context extraction
- **Analysis Agent**: Pydantic AI for structured outputs (entities, tables)
- **Summarization Agent**: Auto-summarization of documents
- API: `/api/queries` POST with ADK orchestration, fallback handling, event logging
- Complex query support: "Compare entities across documents" with agent collaboration

### Chat Interface
- Real-time chat with input, history, and streaming responses (SSE/WebSocket)
- Query refinement suggestions
- Export chat to PDF (jsPDF with pagination)
- **Entity visualization**: React charts (recharts) for structured outputs
- Multi-user collaboration: see peer queries/answers in real-time
- Backend integration: polls/orchestrates agent responses

### Additional Features
- **Performance**: Redis caching, rate limiting, PDF processing (up to 2000 chunks)
- **Security**: Input sanitization, API authorization, secret scanning (detect-secrets)
- **Testing**: 8+ pytest tests (agents, services), 15+ Jest tests (frontend), 2 Playwright e2e tests
- **Deployment**: Dockerized, CORS/HTTPS configured

### New Additions (December 2025)
- **Google Agent Builder (ADK)**: Full Dialogflow CX integration with multi-level fallback
- **Entity Charts**: Bar/pie chart visualization with recharts
- **Advanced PDF Export**: jsPDF with proper formatting and pagination
- **SSE Streaming**: `/api/queries/stream` endpoint for real-time agent events
- **Pre-commit Hooks**: detect-secrets, black, flake8, eslint
- **Comprehensive Testing**: 25+ total tests across backend, frontend, and e2e

## Testing

### Backend (pytest)
```bash
cd apps/backend
pytest -v  # 8+ tests
```

### Frontend (Jest)
```bash
cd apps/frontend
npm test              # 15+ unit tests
npm run test:watch    # Watch mode
```

### E2E (Playwright)
```bash
cd apps/frontend
npm run test:e2e  # 2 e2e tests
```

## Security

Pre-commit hooks automatically scan for secrets before commits:
```bash
pip install pre-commit
pre-commit install
pre-commit run --all-files
```

## Documentation
- **IMPLEMENTATION_COMPLETE.md** — Full list of new features and requirements
- **PRE_COMMIT_SETUP.md** — Setup instructions for pre-commit hooks
- **diagrams/architecture.mmd** — System architecture diagram
