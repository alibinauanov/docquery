import asyncio
from dataclasses import dataclass
from typing import Any, Callable, Awaitable

import google.auth
from google.auth.transport.requests import AuthorizedSession
from pydantic import BaseModel, Field
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langchain.output_parsers import PydanticOutputParser
from langchain.prompts import ChatPromptTemplate
from langchain.schema import HumanMessage

try:  # Optional, falls back to LangChain parser if missing
    from pydantic_ai import Agent as PydanticAIAgent
except Exception:  # pragma: no cover - optional dependency
    PydanticAIAgent = None

from app.services.vector_store import vector_store
from app.services.embeddings import embedding_client
from app.core.settings import settings
from app.services.cache import TTLCache
from app.core.db import SessionLocal
from app.models.chunk import DocumentChunk


AgentEventHandler = Callable[[dict[str, Any]], Awaitable[None] | None]

@dataclass
class AgentResult:
    answer: str
    citations: list[str]
    trace: dict[str, Any]
    summary: str | None = None


class GoogleADKOrchestrator:
    """
    Google Agent Builder (Dialogflow CX) orchestrator for multi-agent coordination.
    Falls back to internal orchestrator when ADK is disabled or missing.
    """

    def __init__(self) -> None:
        self.enabled = bool(getattr(settings, "adk_enabled", False) and settings.adk_agent_uri)
        self._client = None
        self._session: AuthorizedSession | None = None
        self._predict_url: str | None = None
        self._dialogflow_client = None
        
        if not self.enabled:
            return
        
        # Try Dialogflow CX (Google Agent Builder)
        try:
            from google.cloud.dialogflowcx_v3 import SessionsClient, DetectIntentRequest, QueryInput, TextInput
            
            self._dialogflow_client = SessionsClient()
            self._dialogflow_types = {
                "DetectIntentRequest": DetectIntentRequest,
                "QueryInput": QueryInput,
                "TextInput": TextInput,
            }
            client_found = True
        except Exception:
            self._dialogflow_client = None
            client_found = False
        
        # Fallback to Vertex AI Prediction Service
        if not client_found:
            try:
                from google.cloud import aiplatform  # type: ignore
                from google.cloud.aiplatform.gapic import PredictionServiceClient  # type: ignore

                api_endpoint = f"{settings.vertex_location}-aiplatform.googleapis.com"
                aiplatform.init(project=settings.vertex_project, location=settings.vertex_location)
                self._client = PredictionServiceClient(client_options={"api_endpoint": api_endpoint})  # pragma: no cover
                client_found = True
            except Exception:
                self._client = None
        
        # HTTP fallback
        try:
            credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
            self._session = AuthorizedSession(credentials)  # type: ignore[arg-type]
            uri = settings.adk_agent_uri or ""
            suffix = "" if uri.endswith(":predict") else ":predict"
            self._predict_url = f"https://{settings.vertex_location}-aiplatform.googleapis.com/v1/{uri}{suffix}"
        except Exception:
            self._session = None
            self._predict_url = None
        
        if not client_found and not self._session:
            self.enabled = False

    async def run(self, question: str, document_ids: list[str], top_k: int) -> AgentResult:
        if not self.enabled or not (self._dialogflow_client or self._client or (self._session and self._predict_url)):
            raise RuntimeError("ADK is not configured")

        instance = {"question": question, "document_ids": document_ids, "top_k": top_k}
        trace: dict[str, Any] = {"target": settings.adk_agent_uri}
        loop = asyncio.get_running_loop()
        last_error: Exception | None = None

        # Primary: Dialogflow CX Agent
        if self._dialogflow_client and settings.adk_agent_uri:
            try:
                DetectIntentRequest = self._dialogflow_types["DetectIntentRequest"]
                QueryInput = self._dialogflow_types["QueryInput"]
                TextInput = self._dialogflow_types["TextInput"]
                
                session_path = f"{settings.adk_agent_uri}/sessions/{hash(question) % 10000}"
                
                text_input = TextInput(text=question)
                query_input = QueryInput(text=text_input, language_code="ru")
                request = DetectIntentRequest(session=session_path, query_input=query_input)
                
                def _dialogflow_call() -> Any:
                    return self._dialogflow_client.detect_intent(request=request)
                
                response = await loop.run_in_executor(None, _dialogflow_call)
                
                answer = ""
                for msg in response.query_result.response_messages:
                    if hasattr(msg, "text") and msg.text:
                        answer += " ".join(msg.text.text)
                
                return AgentResult(
                    answer=answer or "No response from agent",
                    citations=[f"doc:{doc_id}" for doc_id in document_ids],
                    trace=trace | {"dialogflow_response": str(response), "mode": "dialogflow_cx"},
                    summary=None,
                )
            except Exception as exc:
                trace["dialogflow_error"] = str(exc)
                last_error = exc

        # Fallback to Vertex AI Prediction
        if self._client:
            def _grpc_call() -> Any:
                return self._client.predict(endpoint=settings.adk_agent_uri, instances=[instance])  # pragma: no cover

            try:
                raw = await loop.run_in_executor(None, _grpc_call)
                # PredictionServiceClient returns an object with `predictions`
                return self._parse_prediction(raw, trace | {"transport": "grpc"})
            except Exception as exc:  # pragma: no cover - network/client errors
                trace["grpc_error"] = str(exc)
                last_error = exc

        if self._session and self._predict_url:
            def _http_call() -> Any:
                response = self._session.post(self._predict_url, json={"instances": [instance]}, timeout=60)
                response.raise_for_status()
                return response.json()

            try:
                raw = await loop.run_in_executor(None, _http_call)
                return self._parse_prediction(raw, trace | {"transport": "http"})
            except Exception as exc:  # pragma: no cover - network/client errors
                trace["http_error"] = str(exc)
                last_error = exc

        raise RuntimeError(f"ADK request failed: {last_error}")  # pragma: no cover

    def _parse_prediction(self, raw: Any, trace: dict[str, Any]) -> AgentResult:
        predictions: list[Any] = []
        if hasattr(raw, "predictions"):
            predictions = list(getattr(raw, "predictions") or [])
        elif isinstance(raw, dict):
            predictions = raw.get("predictions") or raw.get("prediction") or []
        elif isinstance(raw, list):
            predictions = raw
        pred = predictions[0] if predictions else (raw if isinstance(raw, dict) else {})
        answer = (
            (pred.get("answer") if isinstance(pred, dict) else None)
            or (pred.get("output") if isinstance(pred, dict) else None)
            or "No answer"
        )
        citations = (pred.get("citations") if isinstance(pred, dict) else None) or []
        summary = (pred.get("summary") if isinstance(pred, dict) else None)
        return AgentResult(
            answer=answer,
            citations=citations if isinstance(citations, list) else [],
            trace=trace | {"adk_raw": raw, "mode": "adk"},
            summary=summary,
        )


class ExtractionSchema(BaseModel):
    entities: list[str] = Field(default_factory=list, description="Key entities mentioned in the context")
    tables: list[str] = Field(default_factory=list, description="Table-like data points or summaries")
    reasoning: str


class RetrieverAgent:
    def __init__(self) -> None:
        def _normalize_model(name: str) -> str:
            return name if name.startswith(("models/", "tunedModels/")) else f"models/{name}"

        chat_model_name = _normalize_model(settings.chat_model)
        self.llm = ChatGoogleGenerativeAI(
            model=chat_model_name,
            google_api_key=settings.gemini_api_key,
            temperature=0,
        )
        emb_model_name = _normalize_model(settings.embedding_model)
        # Embeddings wrapper for LangChain consistency if needed later
        self.embeddings = GoogleGenerativeAIEmbeddings(
            model=emb_model_name,
            google_api_key=settings.gemini_api_key,
        )
        self.prompt = ChatPromptTemplate.from_template(
            "You answer questions about PDFs using only the provided context.\n"
            "Return a concise Markdown response with clear sections and bullets.\n"
            "Structure:\n"
            "- Summary: 2–4 bullet points.\n"
            "- Key Details: bullet list of specifics from context (names, dates, numbers).\n"
            "- If user asks for an email/letter, include a short draft under 'Draft'.\n"
            "If the context is empty, say you do not have enough information.\n"
            "Question: {question}\n"
            "Context:\n{context}"
        )

    async def run(self, question: str, document_ids: list[str], top_k: int = 5) -> dict[str, Any]:
        try:
            query_vector = embedding_client.embed_query(question)
        except Exception:
            # Fallback to raw chunks if embedding backend is unavailable
            return await self._fallback_chunks(document_ids, reason="embed_query_error")
        matches = vector_store.query(query_vector, doc_ids=document_ids, top_k=top_k)
        contexts: list[str] = []
        for m in matches:
            metadata = m.get("metadata") if isinstance(m, dict) else getattr(m, "metadata", None)
            if metadata and isinstance(metadata, dict):
                text = metadata.get("text")
                if text:
                    contexts.append(text)
        if not contexts:
            # If nothing returned from vector store, fallback to DB chunks
            return await self._fallback_chunks(document_ids, reason="no_vector_hits")

        context_text = "\n\n".join(contexts) if contexts else "No context found."
        try:
            llm_response = await self.llm.ainvoke(self.prompt.format_messages(question=question, context=context_text))
            answer = llm_response.content.strip() if llm_response and llm_response.content else "No answer."
        except Exception:
            # Offline/dev fallback: stitch context into a lightweight answer
            snippet = "\n".join(contexts[:3])
            answer = snippet or f"Answer for '{question}'"

        return {"answer": answer, "context": contexts, "chunks": matches}

    async def _fallback_chunks(self, document_ids: list[str], reason: str) -> dict[str, Any]:
        contexts: list[str] = []
        chunks: list[dict[str, Any]] = []
        async with SessionLocal() as session:
            res = await session.execute(
                select(DocumentChunk).where(DocumentChunk.document_id.in_(document_ids)).order_by(DocumentChunk.chunk_idx).limit(10)
            )
            rows = res.scalars().all()
            for row in rows:
                contexts.append(row.text)
                chunks.append({"id": row.vector_id, "metadata": {"doc_id": row.document_id, "text": row.text}})
        return {"answer": "Using raw document context", "context": contexts, "chunks": chunks, "fallback": reason}


class AnalysisAgent:
    def __init__(self) -> None:
        def _normalize_model(name: str) -> str:
            return name if name.startswith(("models/", "tunedModels/")) else f"models/{name}"

        chat_model_name = _normalize_model(settings.chat_model)
        self.llm = ChatGoogleGenerativeAI(model=chat_model_name, google_api_key=settings.gemini_api_key, temperature=0)
        self.parser = PydanticOutputParser(pydantic_object=ExtractionSchema)
        self.prompt = ChatPromptTemplate.from_template(
            "Extract structured insights from the context relevant to the question.\n"
            "{format_instructions}\n"
            "Question: {question}\n"
            "Context:\n{context}"
        )
        # Optional Pydantic AI agent
        if PydanticAIAgent:
            self.ai_agent = PydanticAIAgent(
                model=chat_model_name,
                system_prompt="Return structured entities and tables JSON strictly following the schema.",
            )
        else:
            self.ai_agent = None

    async def run(self, question: str, retrieved: dict[str, Any]) -> dict[str, Any]:
        contexts = retrieved.get("context") or []
        context_text = "\n\n".join(contexts) if contexts else "No context."
        if self.ai_agent:
            try:
                result = await self.ai_agent.run_async(
                    f"Question: {question}\nContext:\n{context_text}",
                    result_type=ExtractionSchema,
                )
                return result.data.model_dump()  # type: ignore[attr-defined]
            except Exception:
                # Fall back to LangChain parsing below
                pass

        messages = self.prompt.format_messages(
            question=question,
            context=context_text,
            format_instructions=self.parser.get_format_instructions(),
        )
        try:
            llm_response = await self.llm.ainvoke(messages)
            parsed = self.parser.parse(llm_response.content)
            return parsed.model_dump()
        except Exception:
            # Graceful fallback when LLM is unavailable
            return {
                "entities": contexts[:3],
                "tables": [],
                "reasoning": "Structured analysis unavailable; returning raw context excerpts.",
            }


class SummarizationAgent:
    async def run(self, document_id: str) -> dict[str, Any]:
        prompt = f"Summarize document {document_id} in 3 bullets."
        try:
            llm = ChatGoogleGenerativeAI(
                model=settings.chat_model,
                google_api_key=settings.gemini_api_key,
                temperature=0,
            )
            resp = await llm.ainvoke([HumanMessage(content=prompt)])
            content = resp.content if resp else ""
        except Exception:
            content = ""
        return {"summary": content or f"Auto-summary for {document_id}"}


class AgentOrchestrator:
    def __init__(self) -> None:
        self.retriever = RetrieverAgent()
        self.analysis = AnalysisAgent()
        self.summarizer = SummarizationAgent()
        self.adk = GoogleADKOrchestrator()
        self.cache = TTLCache(ttl_seconds=settings.cache_ttl_seconds, maxsize=256)

    async def query(
        self,
        question: str,
        document_ids: list[str],
        top_k: int = 5,
        on_event: AgentEventHandler | None = None,
        use_adk: bool | None = None,
    ) -> AgentResult:
        async def emit(kind: str, payload: dict[str, Any] | None = None) -> None:
            if on_event:
                await on_event({"type": kind, **(payload or {})})

        cache_key = (question, tuple(document_ids or []), top_k, bool(use_adk), settings.adk_enabled)
        cached = await self.cache.get(cache_key)
        if cached:
            await emit("cache_hit", {"answer": cached.answer, "summary": cached.summary})
            return cached

        async def run_internal(fallback_reason: str | None = None) -> AgentResult:
            trace: dict[str, Any] = {"mode": "local"}
            if fallback_reason:
                trace["fallback"] = fallback_reason
            await emit("retriever_start", {"documents": document_ids, "top_k": top_k})
            try:
                retrieved = await self.retriever.run(question, document_ids, top_k=top_k)
                await emit("retriever_complete", {"chunks": retrieved.get("chunks"), "context": retrieved.get("context")})
            except Exception as exc:
                retrieved = {"answer": "Retrieval failed", "context": [], "chunks": []}
                await emit("retriever_error", {"error": str(exc)})

            await emit("analysis_start")
            try:
                structured = await self.analysis.run(question, retrieved)
                await emit("analysis_complete", {"analysis": structured})
            except Exception as exc:  # pragma: no cover - defensive fallback
                structured = {"entities": [], "tables": [], "reasoning": f"Analysis failed: {exc}"}
                await emit("analysis_error", {"error": str(exc)})

            summary = None
            if document_ids:
                await emit("summarization_start", {"document_id": document_ids[0]})
                try:
                    summary_resp = await self.summarizer.run(document_ids[0])
                    summary = summary_resp.get("summary")
                    await emit("summarization_complete", {"summary": summary})
                except Exception as exc:  # pragma: no cover - defensive fallback
                    await emit("summarization_error", {"error": str(exc)})

            answer = retrieved.get("answer") or f"Answer for '{question}'"
            await emit("final", {"answer": answer, "analysis": structured, "summary": summary})
            return AgentResult(
                answer=answer,
                citations=retrieved.get("context", []),
                trace=trace | {"retriever": retrieved, "analysis": structured},
                summary=summary,
            )

        # Use ADK orchestrator when explicitly enabled
        if (use_adk or settings.adk_enabled) and self.adk.enabled:
            await emit("adk_start", {"documents": document_ids})
            try:
                adk_result = await self.adk.run(question, document_ids, top_k)
                await emit(
                    "adk_complete",
                    {"result": adk_result.trace, "answer": adk_result.answer, "summary": adk_result.summary},
                )
                return adk_result
            except Exception as exc:
                await emit("adk_error", {"error": str(exc)})
                await emit("fallback_start", {"reason": "adk_error"})
                result = await run_internal(fallback_reason=str(exc))
                await self.cache.set(cache_key, result)
                return result

        result = await run_internal()
        await self.cache.set(cache_key, result)
        return result


orchestrator = AgentOrchestrator()
