"""Compare chunk-level semantic, lexical and hybrid retrieval on the same cases."""

import argparse
import json
from pathlib import Path
from time import perf_counter
from uuid import UUID

from sqlalchemy.orm import Session

from app.benchmark import score
from app.config import settings
from app.database import engine
from app.embeddings import get_embedding_provider
from app.hybrid import hybrid_search, lexical_search
from app.reranking import TEIReranker
from app.retrieval import search_chunks


def compare(session, provider, workspace_id, cases, k, reranker=None):
    if not cases or not 1 <= k <= 50:
        raise ValueError("Provide cases and k between 1 and 50")
    results = {}
    modes = ["semantic", "lexical", "hybrid"]
    if reranker is not None:
        modes.append("hybrid_reranked")
    for mode in modes:
        rows = []
        for case in cases:
            query = case["query"].strip()
            relevant = {(label["filename"], label["chunk_index"]) for label in case["relevant"]}
            if not query or not relevant:
                raise ValueError("Each case needs a query and relevant labels")
            start = perf_counter()
            if mode == "semantic":
                hits = search_chunks(session, workspace_id, query, k, provider)
            elif mode == "lexical":
                hits = lexical_search(session, workspace_id, query, k)
            else:
                hits = hybrid_search(
                    session,
                    workspace_id,
                    query,
                    k,
                    provider,
                    reranker if mode == "hybrid_reranked" else None,
                )
            latency = (perf_counter() - start) * 1000
            ranked = [(hit["filename"], hit["chunk_index"]) for hit in hits]
            rows.append(
                {
                    "query": query,
                    "ranked": ranked,
                    **score(ranked, relevant),
                    "latency_ms": round(latency, 2),
                }
            )
        results[mode] = {
            "cases": rows,
            "mean_recall_at_k": sum(r["recall"] for r in rows) / len(rows),
            "mrr_at_k": sum(r["reciprocal_rank"] for r in rows) / len(rows),
            "mean_latency_ms": round(sum(r["latency_ms"] for r in rows) / len(rows), 2),
        }
    return {
        "workspace_id": str(workspace_id),
        "model": provider.model_id,
        "k": k,
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace-id", type=UUID, required=True)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--k", type=int, default=2)
    parser.add_argument("--rerank", action="store_true")
    args = parser.parse_args()
    if args.rerank and not settings.reranker_base_url:
        parser.error("Configure RERANKER_BASE_URL first")
    reranker = TEIReranker(settings.reranker_base_url) if args.rerank else None
    cases = json.loads(args.cases.read_text())
    with Session(engine) as session:
        result = compare(
            session, get_embedding_provider(), args.workspace_id, cases, args.k, reranker
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
