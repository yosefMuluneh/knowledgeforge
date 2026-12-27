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

    llm_base_url: str = "http://localhost:11434/v1"
    llm_model: str = ""
    llm_api_key: SecretStr = SecretStr("ollama")
    llm_timeout: float = 60.0

    reranker_base_url: str = ""

    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")


settings = Settings()
