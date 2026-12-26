from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://knowledgeforge:knowledgeforge@localhost:5435/knowledgeforge"

    storage_root: Path = Path("storage")
    max_pdf_bytes: int = 10 * 1024 * 1024

    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")


settings = Settings()
