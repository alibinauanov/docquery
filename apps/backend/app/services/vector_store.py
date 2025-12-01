from typing import Iterable, List, Protocol

from app.core.settings import settings


class VectorStore(Protocol):
    def upsert(self, vectors: list[dict]) -> None: ...
    def delete(self, vector_ids: Iterable[str]) -> None: ...
    def query(
        self, embedding: List[float], doc_ids: list[str] | None = None, document_ids: list[str] | None = None, top_k: int = 5
    ) -> list[dict]: ...


class PineconeStore:
    def __init__(self) -> None:
        try:
            from pinecone import Pinecone
        except Exception as exc:  # pragma: no cover - optional import
            raise RuntimeError("Pinecone backend requested but pinecone package is missing") from exc

        if not (settings.pinecone_api_key and settings.pinecone_host and settings.pinecone_index):
            raise ValueError("Pinecone credentials and host are required")
        self.client = Pinecone(api_key=settings.pinecone_api_key)
        self.index = self.client.Index(host=settings.pinecone_host)
        self.namespace = settings.pinecone_namespace

    def upsert(self, vectors: list[dict]) -> None:
        self.index.upsert(vectors=vectors, namespace=self.namespace)

    def delete(self, vector_ids: Iterable[str]) -> None:
        self.index.delete(ids=list(vector_ids), namespace=self.namespace)

    def query(
        self,
        embedding: List[float],
        doc_ids: list[str] | None = None,
        document_ids: list[str] | None = None,
        top_k: int = 5,
    ) -> list[dict]:
        targets = doc_ids if doc_ids is not None else document_ids
        flt = {"doc_id": {"$in": targets}} if targets else None
        res = self.index.query(
            vector=embedding,
            top_k=top_k,
            include_metadata=True,
            namespace=self.namespace,
            filter=flt,
        )
        if not res or not res.matches:
            return []
        serialized = []
        for match in res.matches:
            serialized.append(
                {
                    "id": getattr(match, "id", None),
                    "score": getattr(match, "score", None),
                    "metadata": getattr(match, "metadata", None),
                }
            )
        return serialized


class ChromaStore:
    def __init__(self) -> None:
        try:
            import chromadb
        except Exception as exc:  # pragma: no cover - optional import
            raise RuntimeError("Chroma backend requested but chromadb package is missing") from exc

        from urllib.parse import urlsplit

        host = "localhost"
        port = 8000
        if settings.chroma_url:
            parsed = urlsplit(settings.chroma_url)
            host = parsed.hostname or host
            port = parsed.port or port

        self.client = chromadb.HttpClient(host=host, port=port)
        self.collection = self.client.get_or_create_collection(name=settings.pinecone_index or "docquery")

    def upsert(self, vectors: list[dict]) -> None:
        ids = [v["id"] for v in vectors]
        embeddings = [v["values"] for v in vectors]
        metadatas = [v.get("metadata") for v in vectors]
        self.collection.upsert(ids=ids, embeddings=embeddings, metadatas=metadatas)

    def delete(self, vector_ids: Iterable[str]) -> None:
        self.collection.delete(ids=list(vector_ids))

    def query(
        self,
        embedding: List[float],
        doc_ids: list[str] | None = None,
        document_ids: list[str] | None = None,
        top_k: int = 5,
    ) -> list[dict]:
        targets = doc_ids if doc_ids is not None else document_ids
        where = {"doc_id": {"$in": targets}} if targets else None
        res = self.collection.query(query_embeddings=[embedding], n_results=top_k, where=where, include=["metadatas"])
        matches = []
        for idx, metadatas in enumerate(res.get("metadatas") or []):
            metadata = metadatas[0] if isinstance(metadatas, list) else metadatas
            matches.append(
                {
                    "id": (res.get("ids") or [[]])[idx][0],
                    "score": (res.get("distances") or [[]])[idx][0] if res.get("distances") else None,
                    "metadata": metadata,
                }
            )
        return matches


class FaissStore:
    def __init__(self) -> None:
        try:
            import faiss  # type: ignore
        except Exception as exc:  # pragma: no cover - optional import
            raise RuntimeError("FAISS backend requested but faiss-cpu package is missing") from exc
        import numpy as np  # type: ignore

        self.faiss = faiss
        self.np = np
        self.index_path = settings.faiss_index_path
        self.index = None
        self.metadata: dict[str, dict] = {}
        self.vector_ids: list[str] = []
        self._load()

    def _load(self) -> None:
        try:
            self.index = self.faiss.read_index(self.index_path)
        except Exception:
            dim = settings.embedding_dim or 768
            self.index = self.faiss.IndexFlatL2(dim)

    def _persist(self) -> None:
        if self.index_path:
            self.faiss.write_index(self.index, self.index_path)

    def upsert(self, vectors: list[dict]) -> None:
        ids = [v["id"] for v in vectors]
        embeddings = self.np.array([v["values"] for v in vectors]).astype("float32")
        if not self.index.is_trained and hasattr(self.index, "train"):
            self.index.train(embeddings)
        self.index.add(embeddings)
        for idx, vector_id in enumerate(ids):
            self.metadata[vector_id] = vectors[idx].get("metadata", {})
            self.metadata[vector_id]["values"] = vectors[idx]["values"]
        self._persist()
        self.vector_ids.extend(ids)

    def delete(self, vector_ids: Iterable[str]) -> None:
        # FAISS flat index does not support deletion easily; soft-delete metadata and rebuild.
        to_remove = set(vector_ids)
        keep_ids = [vid for vid in self.vector_ids if vid not in to_remove]
        keep_vectors = [self.metadata.get(vid, {}).get("values") for vid in keep_ids]
        keep_vectors = [v for v in keep_vectors if v is not None]
        if keep_vectors:
            dim = len(keep_vectors[0])
        else:
            dim = settings.embedding_dim or 768
        self.index = self.faiss.IndexFlatL2(dim)
        if keep_vectors:
            self.index.add(self.np.array(keep_vectors).astype("float32"))
        self._persist()
        self.vector_ids = keep_ids

    def query(
        self,
        embedding: List[float],
        doc_ids: list[str] | None = None,
        document_ids: list[str] | None = None,
        top_k: int = 5,
    ) -> list[dict]:
        if self.index.ntotal == 0:
            return []
        query = self.np.array([embedding]).astype("float32")
        scores, idxs = self.index.search(query, top_k)
        matches = []
        for score, idx in zip(scores[0], idxs[0]):
            if idx == -1:
                continue
            vector_id = self.vector_ids[idx] if idx < len(self.vector_ids) else None
            meta = self.metadata.get(vector_id or "", {})
            if doc_ids or document_ids:
                targets = set(doc_ids or document_ids or [])
                doc_id = meta.get("doc_id")
                if doc_id and doc_id not in targets:
                    continue
            matches.append({"id": vector_id, "score": float(score), "metadata": meta})
        return matches


class HybridStore:
    """
    Wrap a primary remote store and always mirror to local FAISS so the app keeps working
    when the remote backend (Pinecone/Chroma) is unreachable.
    """

    def __init__(self, primary: VectorStore | None, fallback: VectorStore) -> None:
        self.primary = primary
        self.fallback = fallback

    def upsert(self, vectors: list[dict]) -> None:
        if self.primary:
            try:
                self.primary.upsert(vectors)
            except Exception:
                self.primary = None
        self.fallback.upsert(vectors)

    def delete(self, vector_ids: Iterable[str]) -> None:
        if self.primary:
            try:
                self.primary.delete(vector_ids)
            except Exception:
                self.primary = None
        self.fallback.delete(vector_ids)

    def query(
        self,
        embedding: List[float],
        doc_ids: list[str] | None = None,
        document_ids: list[str] | None = None,
        top_k: int = 5,
    ) -> list[dict]:
        if self.primary:
            try:
                res = self.primary.query(embedding, doc_ids=doc_ids, document_ids=document_ids, top_k=top_k)
                if res:
                    return res
            except Exception:
                self.primary = None
        return self.fallback.query(embedding, doc_ids=doc_ids, document_ids=document_ids, top_k=top_k)


def _init_vector_store() -> VectorStore:
    backend = (settings.vector_backend or "pinecone").lower()
    fallback = FaissStore()
    primary: VectorStore | None = None
    try:
        if backend == "pinecone":
            primary = PineconeStore()
        elif backend == "chroma":
            primary = ChromaStore()
        elif backend == "faiss":
            primary = FaissStore()
        else:
            raise ValueError(f"Unsupported vector backend: {backend}")
    except Exception:
        primary = None
    return HybridStore(primary, fallback)


vector_store: VectorStore = _init_vector_store()
