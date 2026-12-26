from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://knowledgeforge:knowledgeforge@localhost:5435/knowledgeforge"

    storage_root: Path = Path("storage")
    max_pdf_bytes: int = 10 * 1024 * 1024

    embedding_base_url: str = "https://api.openai.com/v1"
    embedding_model: str = "text-embedding-3-small"
    embedding_api_key: SecretStr = SecretStr("")

    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")


settings = Settings()
