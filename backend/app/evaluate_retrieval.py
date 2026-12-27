"""Evaluate labeled queries: uv run python -m app.evaluate_retrieval path/to/cases.json."""

import argparse
import json
import time
from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from app.database import engine
from app.embeddings import get_embedding_provider
from app.retrieval import search_chunks


def evaluate(session, provider, cases: list[dict], k: int) -> dict:
    if not cases or k < 1:
        raise ValueError("Provide at least one case and a positive k")
    recalls, reciprocal_ranks, latencies = [], [], []
    for case in cases:
        relevant = {str(UUID(value)) for value in case["relevant_document_ids"]}
        if not relevant:
            raise ValueError("Each case needs at least one relevant document")
        start = time.perf_counter()
        hits = search_chunks(session, UUID(case["workspace_id"]), case["query"], k, provider)
        latencies.append((time.perf_counter() - start) * 1000)
        # Evaluate document-level retrieval; repeated chunks do not count twice.
        ranked = list(dict.fromkeys(str(hit["document_id"]) for hit in hits))
        recalls.append(len(relevant.intersection(ranked)) / len(relevant))
        reciprocal_ranks.append(next((1 / i for i, doc in enumerate(ranked, 1)
                                      if doc in relevant), 0.0))
    return {
        "cases": len(cases),
        "k": k,
        "model": provider.model_id,
        "document_recall_at_k": sum(recalls) / len(cases),
        "document_mrr_at_k": sum(reciprocal_ranks) / len(cases),
        "mean_latency_ms": sum(latencies) / len(cases),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cases", type=Path)
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text())
    with Session(engine) as session:
        result = evaluate(session, get_embedding_provider(), cases, args.k)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
