from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "local"
    dev_login_enabled: bool = True
    local_dev_mode: bool = True
    local_storage_path: str = "./data/uploads"
    cors_origins: List[str] = ["http://localhost:3000", "http://127.0.0.1:3000", "*"]
    database_url: str = "postgresql+asyncpg://docquery:docquery@db:5432/docquery"
    database_fallback_url: str = "sqlite+aiosqlite:///./docquery.db"
    redis_url: str = "redis://cache:6379/0"
    s3_bucket: str = "docquery"
    s3_endpoint: str = "http://minio:9000"
    s3_access_key: str = "minio"
    s3_secret_key: str = "minio123"
    auth_secret: str = "replace-with-real-secret"
    google_client_id: str = "GOOGLE_CLIENT_ID"
    google_client_secret: str = "GOOGLE_CLIENT_SECRET"
    vertex_project: str = "PROJECT_ID"
    vertex_location: str = "us-central1"
    faiss_index_path: str = "/data/faiss.index"
    pinecone_api_key: str | None = None
    pinecone_host: str | None = None
    pinecone_index: str | None = None
    pinecone_namespace: str = "default"
    chroma_url: str | None = None
    vector_backend: str = "pinecone"
    embedding_model: str = "text-embedding-004"
    embedding_dim: int = 768
    gemini_api_key: str | None = None
    chat_model: str = "gemini-pro"
    adk_enabled: bool = False
    adk_agent_uri: str | None = None
    upload_max_mb: int = 20
    cache_ttl_seconds: int = 300
    https_enabled: bool = False
    allowed_hosts: List[str] = ["localhost", "127.0.0.1", "backend", "*"]
    question_max_chars: int = 2000


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
