"""Embedding provider contract and hosted/local HTTP implementations."""

import json
import math
from typing import Protocol
from urllib.request import Request, urlopen

EMBEDDING_DIMENSIONS = 1024


class EmbeddingProvider(Protocol):
    @property
    def model_id(self) -> str: ...

    def embed(self, texts: list[str]) -> list[list[float]]: ...


def validate_vectors(vectors: list[list[float]], count: int) -> None:
    if len(vectors) != count:
        raise ValueError("Embedding count mismatch")
    for vector in vectors:
        if len(vector) != EMBEDDING_DIMENSIONS:
            raise ValueError("Embedding dimension mismatch")
        if not all(isinstance(value, (int, float)) and math.isfinite(value) for value in vector):
            raise ValueError("Embedding contains invalid values")
        if not any(vector):
            raise ValueError("Embedding must not be zero")


class OpenAICompatibleEmbeddings:
    def __init__(self, *, base_url: str, api_key: str, model: str, timeout: float = 30):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    @property
    def model_id(self) -> str:
        return f"{self.base_url}:{self.model}:{EMBEDDING_DIMENSIONS}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if not self.api_key:
            raise ValueError("Embedding API key is not configured")
        request = Request(
            f"{self.base_url}/embeddings",
            data=json.dumps({"model": self.model, "input": texts}).encode(),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urlopen(request, timeout=self.timeout) as response:
            data = json.load(response)["data"]
        ordered = sorted(data, key=lambda item: item["index"])
        if [item["index"] for item in ordered] != list(range(len(texts))):
            raise ValueError("Invalid embedding response indices")
        vectors = [item["embedding"] for item in ordered]
        validate_vectors(vectors, len(texts))
        return vectors


class GeminiEmbeddings:
    """Gemini embedding API adapter with a fixed 1024-dimensional output."""

    def __init__(self, *, api_key: str, model: str, timeout: float = 45):
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    @property
    def model_id(self) -> str:
        return f"google:models/{self.model}:{EMBEDDING_DIMENSIONS}"

    def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        if not texts:
            return []
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is not configured")
        body = {
            "requests": [
                {
                    "model": f"models/{self.model}",
                    "content": {"parts": [{"text": text}]},
                    "taskType": task_type,
                    "outputDimensionality": EMBEDDING_DIMENSIONS,
                }
                for text in texts
            ]
        }
        request = Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:batchEmbedContents",
            data=json.dumps(body).encode(),
            headers={
                "x-goog-api-key": self.api_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urlopen(request, timeout=self.timeout) as response:
            data = json.load(response)["embeddings"]
        vectors = [item["values"] for item in data]
        validate_vectors(vectors, len(texts))
        return vectors

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts, "RETRIEVAL_DOCUMENT")

    def embed_query(self, query: str) -> list[float]:
        return self._embed([query], "RETRIEVAL_QUERY")[0]


def get_embedding_provider() -> EmbeddingProvider:
    from app.config import settings

    if settings.embedding_provider == "gemini":
        return GeminiEmbeddings(
            api_key=settings.gemini_api_key.get_secret_value(),
            model=settings.gemini_embedding_model,
        )
    if settings.embedding_provider == "openai-compatible":
        return OpenAICompatibleEmbeddings(
            base_url=settings.embedding_base_url,
            api_key=settings.embedding_api_key.get_secret_value(),
            model=settings.embedding_model,
        )
    raise ValueError(f"Unsupported embedding provider: {settings.embedding_provider}")
