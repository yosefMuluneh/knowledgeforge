"""Vector retrieval benchmark. Labels identify chunks by filename and chunk index."""

import argparse
import json
from pathlib import Path
from time import perf_counter
from uuid import UUID

from sqlalchemy.orm import Session

from app.database import engine
from app.embeddings import get_embedding_provider
from app.retrieval import search_chunks


def score(ranked: list[tuple[str, int]], relevant: set[tuple[str, int]]) -> dict:
    if not relevant:
        raise ValueError("At least one relevant chunk is required")
    recall = len(set(ranked) & relevant) / len(relevant)
    reciprocal_rank = next(
        (1 / rank for rank, key in enumerate(ranked, start=1) if key in relevant), 0.0
    )
    return {"recall": recall, "reciprocal_rank": reciprocal_rank}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace-id", type=UUID, required=True)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--k", type=int, default=2)
    args = parser.parse_args()
    if not 1 <= args.k <= 50:
        parser.error("--k must be between 1 and 50")
    cases = json.loads(args.cases.read_text())
    if not isinstance(cases, list) or not cases:
        parser.error("Cases must be a non-empty JSON array")
    provider = get_embedding_provider()
    results = []
    with Session(engine) as session:
        for case in cases:
            query = case["query"]
            relevant = {(label["filename"], label["chunk_index"]) for label in case["relevant"]}
            if not query.strip() or not relevant:
                parser.error("Each case needs a query and relevant labels")
            start = perf_counter()
            hits = search_chunks(session, args.workspace_id, query, args.k, provider)
            elapsed_ms = (perf_counter() - start) * 1000
            ranked = [(hit["filename"], hit["chunk_index"]) for hit in hits]
            results.append(
                {
                    "query": query,
                    "ranked": ranked,
                    **score(ranked, relevant),
                    "latency_ms": round(elapsed_ms, 2),
                }
            )
    count = len(results)
    print(
        json.dumps(
            {
                "model": provider.model_id,
                "k": args.k,
                "cases": results,
                "mean_recall_at_k": sum(r["recall"] for r in results) / count,
                "mrr_at_k": sum(r["reciprocal_rank"] for r in results) / count,
                "mean_latency_ms": round(sum(r["latency_ms"] for r in results) / count, 2),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
