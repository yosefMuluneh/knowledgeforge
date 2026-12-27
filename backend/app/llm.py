"""LLM provider contract and OpenAI-compatible chat implementation."""

import json
from typing import Protocol
from urllib.request import Request, urlopen


class LLMProvider(Protocol):
    @property
    def model_id(self) -> str: ...

    def generate(self, *, system: str, user: str) -> str: ...


class OpenAICompatibleLLM:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 60.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    @property
    def model_id(self) -> str:
        return f"{self.base_url}:{self.model}"

    def generate(self, *, system: str, user: str) -> str:
        if not self.model:
            raise ValueError("LLM model is not configured")
        if not self.api_key:
            raise ValueError("LLM API key is not configured")

        request = Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(
                {
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "temperature": 0,
                    "stream": False,
                }
            ).encode(),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with urlopen(request, timeout=self.timeout) as response:
            data = json.load(response)

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ValueError("Invalid LLM response") from exc

        if not isinstance(content, str) or not content.strip():
            raise ValueError("LLM returned empty or invalid content")

        return content.strip()


def get_llm_provider() -> LLMProvider:
    from app.config import settings

    return OpenAICompatibleLLM(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key.get_secret_value(),
        model=settings.llm_model,
        timeout=settings.llm_timeout,
    )
