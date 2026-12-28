from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = (
        "postgresql+psycopg://knowledgeforge:knowledgeforge@localhost:5435/knowledgeforge"
    )

    storage_root: Path = Path("storage")
    max_pdf_bytes: int = 10 * 1024 * 1024

    embedding_base_url: str = "http://localhost:11434/v1"
    embedding_model: str = "qwen3-embedding:0.6b"
    embedding_api_key: SecretStr = SecretStr("ollama")

    # Local Ollama is attempted first. A short timeout lets the remote
    # provider take over instead of tying up the API worker for minutes.
    llm_base_url: str = "http://localhost:11434/v1"
    llm_model: str = ""
    llm_api_key: SecretStr = SecretStr("ollama")
    llm_timeout: float = 20.0

    # Optional Groq fallback. It is disabled automatically until an API key
    # is supplied, so existing local-only installations keep working.
    llm_fallback_enabled: bool = True
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"
    groq_api_key: SecretStr = SecretStr("")
    groq_timeout: float = 45.0
    groq_max_completion_tokens: int = 4096
    groq_reasoning_effort: str = "low"

    reranker_base_url: str = ""

    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")


settings = Settings()
