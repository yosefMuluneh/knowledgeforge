"""Optional cross-encoder reranking via Hugging Face TEI."""

import json
import math
from typing import Protocol
from urllib.request import Request, urlopen


class Reranker(Protocol):
    def scores(self, query: str, texts: list[str]) -> list[float]: ...


class TEIReranker:
    def __init__(self, base_url: str, timeout: float = 30):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def scores(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        request = Request(
            f"{self.base_url}/rerank",
            data=json.dumps(
                {"query": query, "texts": texts, "raw_scores": True, "truncate": True}
            ).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=self.timeout) as response:
            rows = json.load(response)
        scores: dict[int, float] = {}
        for row in rows:
            index, score = row["index"], row["score"]
            if (
                type(index) is not int
                or index in scores
                or not 0 <= index < len(texts)
                or type(score) not in (int, float)
                or not math.isfinite(score)
            ):
                raise ValueError("Invalid reranker response")
            scores[index] = float(score)
        if len(scores) != len(texts):
            raise ValueError("Incomplete reranker response")
        return [scores[i] for i in range(len(texts))]


def rerank(query: str, hits: list[dict], provider: Reranker, limit: int) -> list[dict]:
    if not hits:
        return []
    scores = provider.scores(query, [hit["content"] for hit in hits])
    if len(scores) != len(hits) or not all(math.isfinite(s) for s in scores):
        raise ValueError("Invalid reranker scores")
    ranked = [{**hit, "rerank_score": score} for hit, score in zip(hits, scores, strict=True)]
    return sorted(ranked, key=lambda hit: -hit["rerank_score"])[:limit]
