import json
from io import BytesIO

from app.embeddings import EMBEDDING_DIMENSIONS, GeminiEmbeddings


class FakeResponse(BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def test_gemini_embeddings_batch_request(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["headers"] = request.headers
        captured["timeout"] = timeout
        captured["body"] = json.loads(request.data)
        vector = [0.25] + [0.0] * (EMBEDDING_DIMENSIONS - 1)
        return FakeResponse(json.dumps({"embeddings": [{"values": vector}]}).encode())

    monkeypatch.setattr("app.embeddings.urlopen", fake_urlopen)
    provider = GeminiEmbeddings(api_key="test-key", model="gemini-embedding-001")

    result = provider.embed(["example text"])

    assert len(result) == 1
    assert len(result[0]) == EMBEDDING_DIMENSIONS
    assert captured["url"].endswith(
        "/v1beta/models/gemini-embedding-001:batchEmbedContents"
    )
    assert captured["body"]["requests"][0]["outputDimensionality"] == EMBEDDING_DIMENSIONS
    assert captured["body"]["requests"][0]["taskType"] == "RETRIEVAL_DOCUMENT"
    assert captured["headers"]["X-goog-api-key"] == "test-key"
