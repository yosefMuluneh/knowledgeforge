import io
import json
from unittest.mock import patch

import pytest

from app.llm import FallbackLLM, OpenAICompatibleLLM


@pytest.fixture
def provider():
    return OpenAICompatibleLLM(
        base_url="https://example.test/v1/",
        api_key="test-key",
        model="test-model",
    )


def test_generate(provider):
    payload = {"choices": [{"message": {"content": " Grounded answer. "}}]}

    with patch(
        "app.llm.urlopen",
        return_value=io.BytesIO(json.dumps(payload).encode()),
    ) as mock_open:
        assert provider.generate(system="System prompt", user="Question") == "Grounded answer."

    request = mock_open.call_args.args[0]
    body = json.loads(request.data)

    assert request.full_url == "https://example.test/v1/chat/completions"
    assert request.get_header("User-agent") == "knowledgeforge/1.0"
    assert body["model"] == "test-model"
    assert body["messages"] == [
        {"role": "system", "content": "System prompt"},
        {"role": "user", "content": "Question"},
    ]
    assert body["stream"] is False
    assert provider.model_id == "https://example.test/v1:test-model"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"choices": []},
        {"choices": [{"message": {"content": None}}]},
        {"choices": [{"message": {"content": "  "}}]},
    ],
)
def test_invalid_response(provider, payload):
    with (
        patch("app.llm.urlopen", return_value=io.BytesIO(json.dumps(payload).encode())),
        pytest.raises(ValueError, match="LLM"),
    ):
        provider.generate(system="System", user="Question")


def test_missing_model(provider):
    provider.model = ""
    with pytest.raises(ValueError, match="model"):
        provider.generate(system="System", user="Question")


def test_missing_key(provider):
    provider.api_key = ""
    with pytest.raises(ValueError, match="key"):
        provider.generate(system="System", user="Question")


class StubProvider:
    def __init__(self, model: str, result: str | Exception):
        self.model = model
        self.result = result
        self.calls = 0

    @property
    def model_id(self):
        return self.model

    def generate(self, *, system: str, user: str) -> str:
        self.calls += 1
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def test_fallback_uses_local_when_it_succeeds():
    local = StubProvider("ollama:qwen3", "Local answer")
    remote = StubProvider("groq:llama", "Remote answer")
    provider = FallbackLLM(local, remote)

    assert provider.generate(system="System", user="Question") == "Local answer"
    assert local.calls == 1
    assert remote.calls == 0


def test_fallback_uses_groq_when_local_fails():
    local = StubProvider("ollama:qwen3", TimeoutError("local timed out"))
    remote = StubProvider("groq:llama", "Remote answer")
    provider = FallbackLLM(local, remote)

    assert provider.generate(system="System", user="Question") == "Remote answer"
    assert local.calls == 1
    assert remote.calls == 1


def test_fallback_reports_when_both_providers_fail():
    local = StubProvider("ollama:qwen3", TimeoutError("local timed out"))
    remote = StubProvider("groq:llama", RuntimeError("remote unavailable"))
    provider = FallbackLLM(local, remote)

    with pytest.raises(RuntimeError, match="remote fallback failed"):
        provider.generate(system="System", user="Question")
    assert local.calls == 1
    assert remote.calls == 1


def test_fallback_does_not_hide_unexpected_programming_errors():
    local = StubProvider("ollama:qwen3", TypeError("unexpected programming error"))
    remote = StubProvider("groq:llama", "Remote answer")
    provider = FallbackLLM(local, remote)

    with pytest.raises(TypeError, match="unexpected programming error"):
        provider.generate(system="System", user="Question")

    assert local.calls == 1
    assert remote.calls == 0


def test_provider_includes_optional_request_options():
    provider = OpenAICompatibleLLM(
        base_url="https://api.groq.com/openai/v1",
        api_key="test-key",
        model="openai/gpt-oss-120b",
        request_options={
            "max_completion_tokens": 4096,
            "reasoning_effort": "low",
            "include_reasoning": False,
        },
    )
    payload = {"choices": [{"message": {"content": "Grounded answer"}}]}

    with patch(
        "app.llm.urlopen",
        return_value=io.BytesIO(json.dumps(payload).encode()),
    ) as mock_open:
        assert provider.generate(system="System", user="Question") == "Grounded answer"

    body = json.loads(mock_open.call_args.args[0].data)
    assert body["max_completion_tokens"] == 4096
    assert body["reasoning_effort"] == "low"
    assert body["include_reasoning"] is False
