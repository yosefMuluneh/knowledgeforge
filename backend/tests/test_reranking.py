import io
import json
from unittest.mock import patch

import pytest

from app.reranking import TEIReranker, rerank


def test_tei_scores_preserve_input_order():
    response = io.BytesIO(
        json.dumps([{"index": 1, "score": 3.0}, {"index": 0, "score": -1.0}]).encode()
    )
    with patch("app.reranking.urlopen", return_value=response) as call:
        assert TEIReranker("http://localhost:8080/").scores("query", ["a", "b"]) == [-1.0, 3.0]
        request = call.call_args.args[0]
        assert request.full_url == "http://localhost:8080/rerank"
        assert json.loads(request.data)["texts"] == ["a", "b"]


@pytest.mark.parametrize(
    "rows",
    [
        [{"index": 0, "score": 1}],
        [{"index": 0, "score": 1}, {"index": 0, "score": 2}],
        [{"index": 0, "score": 1}, {"index": 2, "score": 2}],
        [{"index": 0, "score": 1}, {"index": 1, "score": float("nan")}],
    ],
)
def test_invalid_tei_response(rows):
    with (
        patch("app.reranking.urlopen", return_value=io.BytesIO(json.dumps(rows).encode())),
        pytest.raises(ValueError),
    ):
        TEIReranker("http://localhost:8080").scores("q", ["a", "b"])


def test_rerank_rejects_missing_scores():
    class Bad:
        def scores(self, query, texts):
            return []

    with pytest.raises(ValueError):
        rerank("q", [{"content": "a"}], Bad(), 1)
