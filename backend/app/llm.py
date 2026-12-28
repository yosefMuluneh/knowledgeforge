""""LLM provider contract and OpenAI-compatible chat implementations."""

import json
import logging
from typing import Protocol
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)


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
        request_options: dict[str, object] | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.request_options = request_options or {}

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
                    **self.request_options,
                }
            ).encode(),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "User-Agent": "knowledgeforge/1.0",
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


class FallbackLLM:
    """Try a primary provider, then use a fallback if the primary fails."""

    def __init__(self, primary: LLMProvider, fallback: LLMProvider):
        self.primary = primary
        self.fallback = fallback

    @property
    def model_id(self) -> str:
        return f"fallback({self.primary.model_id}->{self.fallback.model_id})"

    def generate(self, *, system: str, user: str) -> str:
        try:
            return self.primary.generate(system=system, user=user)
        except (OSError, ValueError, RuntimeError) as primary_error:
            logger.warning(
                "Primary LLM provider %s failed; trying fallback %s: %s",
                self.primary.model_id,
                self.fallback.model_id,
                primary_error,
            )

        try:
            return self.fallback.generate(system=system, user=user)
        except (OSError, ValueError, RuntimeError) as fallback_error:
            raise RuntimeError(
                "Both the local LLM and remote fallback failed. "
                f"Remote provider error: {fallback_error}"
            ) from fallback_error


def get_llm_provider() -> LLMProvider:
    from app.config import settings

    local = OpenAICompatibleLLM(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key.get_secret_value(),
        model=settings.llm_model,
        timeout=settings.llm_timeout,
    )

    groq_api_key = settings.groq_api_key.get_secret_value()
    if not settings.llm_fallback_enabled or not groq_api_key:
        return local

    remote = OpenAICompatibleLLM(
        base_url=settings.groq_base_url,
        api_key=groq_api_key,
        model=settings.groq_model,
        timeout=settings.groq_timeout,
        request_options={
            "max_completion_tokens": settings.groq_max_completion_tokens,
            "reasoning_effort": settings.groq_reasoning_effort,
            "include_reasoning": False,
        },
    )
    return FallbackLLM(local, remote)
