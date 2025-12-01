import hashlib
import google.generativeai as genai

from app.core.settings import settings


class EmbeddingClient:
    def __init__(self) -> None:
        self.dim = settings.embedding_dim or 256
        self.model = None
        self.use_remote = bool(settings.gemini_api_key) and not settings.local_dev_mode
        if not self.use_remote:
            return
        try:
            genai.configure(api_key=settings.gemini_api_key)
            model_name = settings.embedding_model
            # Gemini embeddings expect the `models/` prefix; allow envs without it.
            if not model_name.startswith(("models/", "tunedModels/")):
                model_name = f"models/{model_name}"
            self.model = model_name
        except Exception:
            # If remote config fails, stick to local embeddings
            self.model = None
            self.use_remote = False

    def _local_embed(self, text: str) -> list[float]:
        """
        Deterministic, offline-friendly embedding based on hashing.
        Keeps lengths consistent with configured embedding_dim.
        """
        vec = [0.0] * self.dim
        payload = text.encode("utf-8", errors="ignore")
        digest = hashlib.sha256(payload).digest()
        for idx, byte in enumerate(digest):
            vec[idx % self.dim] += byte / 255.0
        for idx, byte in enumerate(payload):
            vec[idx % self.dim] += (byte % 23) / 23.0
        norm = sum(v * v for v in vec) ** 0.5 or 1.0
        return [v / norm for v in vec]

    def _embed_remote(self, text: str, task_type: str) -> list[float]:
        if not (self.model and self.use_remote):
            raise ValueError("Remote embeddings are disabled")
        res = genai.embed_content(model=self.model, content=text, task_type=task_type)
        return res["embedding"]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            if self.use_remote and self.model:
                try:
                    vectors.append(self._embed_remote(text, "retrieval_document"))
                    continue
                except Exception:
                    # Ignore and fall back to local embedding
                    self.use_remote = False
            vectors.append(self._local_embed(text))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        if self.use_remote and self.model:
            try:
                return self._embed_remote(text, "retrieval_query")
            except Exception:
                self.use_remote = False
        return self._local_embed(text)


embedding_client = EmbeddingClient()
