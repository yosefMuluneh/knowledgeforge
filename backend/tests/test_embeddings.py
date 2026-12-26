import io
import json
from unittest.mock import patch

import pytest

from app.embeddings import (
    EMBEDDING_DIMENSIONS,
    OpenAICompatibleEmbeddings,
    validate_vectors,
)


def test_validate_vectors():
    vector = [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)
    validate_vectors([vector], 1)
    with pytest.raises(ValueError, match="count"):
        validate_vectors([vector], 2)
    with pytest.raises(ValueError, match="dimension"):
        validate_vectors([[1.0]], 1)
    with pytest.raises(ValueError, match="invalid"):
        validate_vectors([[float("nan")] + vector[1:]], 1)
    with pytest.raises(ValueError, match="zero"):
        validate_vectors([[0.0] * EMBEDDING_DIMENSIONS], 1)


def test_provider_orders_results():
    vector = [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)
    payload = {"data": [{"index": 1, "embedding": vector}, {"index": 0, "embedding": vector}]}
    provider = OpenAICompatibleEmbeddings(
        base_url="https://example.test/v1/", api_key="test", model="test-model"
    )
    with patch("app.embeddings.urlopen", return_value=io.BytesIO(json.dumps(payload).encode())):
        assert provider.embed(["one", "two"]) == [vector, vector]
    assert provider.model_id == f"https://example.test/v1:test-model:{EMBEDDING_DIMENSIONS}"


def test_empty_batch_needs_no_key():
    provider = OpenAICompatibleEmbeddings(base_url="https://example.test/v1", api_key="", model="m")
    assert provider.embed([]) == []
    with pytest.raises(ValueError, match="key"):
        provider.embed(["one"])
