from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = (
        "postgresql+psycopg://knowledgeforge:knowledgeforge@localhost:5435/knowledgeforge"
    )

    storage_backend: str = "local"
    storage_root: Path = Path("storage")
    max_pdf_bytes: int = 10 * 1024 * 1024
    s3_endpoint_url: str = ""
    s3_bucket: str = ""
    s3_access_key_id: SecretStr = SecretStr("")
    s3_secret_access_key: SecretStr = SecretStr("")
    s3_region: str = "auto"

    embedding_provider: str = "openai-compatible"
    embedding_base_url: str = "http://localhost:11434/v1"
    embedding_model: str = "qwen3-embedding:0.6b"
    embedding_api_key: SecretStr = SecretStr("ollama")
    gemini_api_key: SecretStr = SecretStr("")
    gemini_embedding_model: str = "gemini-embedding-001"

    llm_base_url: str = "http://localhost:11434/v1"
    llm_model: str = ""
    llm_api_key: SecretStr = SecretStr("ollama")
    llm_timeout: float = 20.0

    llm_fallback_enabled: bool = True
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"
    groq_api_key: SecretStr = SecretStr("")
    groq_timeout: float = 45.0
    groq_max_completion_tokens: int = 4096
    groq_reasoning_effort: str = "low"

    reranker_base_url: str = ""
    auth_enabled: bool = True
    google_client_id: str = ""
    google_client_secret: SecretStr = SecretStr("")
    google_redirect_uri: str = ""
    session_secret: SecretStr = SecretStr("")
    session_cookie_secure: bool = True
    session_ttl_days: int = 30
    frontend_url: str = ""

    ingestion_worker_enabled: bool = False
    ingestion_poll_interval_seconds: float = 3.0

    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")


settings = Settings()
