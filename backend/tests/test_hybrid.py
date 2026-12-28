from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.database import engine
from app.embeddings import EMBEDDING_DIMENSIONS
from app.hybrid import hybrid_search, lexical_search, reciprocal_rank_fusion
from app.models import Document, DocumentChunk, Workspace
from app.reranking import rerank


class Provider:
    model_id = "hybrid-test"

    def embed(self, texts):
        return [[1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1) for _ in texts]


class Reverse:
    def scores(self, query, texts):
        return list(range(len(texts)))


def test_fusion():
    a, b = uuid4(), uuid4()
    rows = reciprocal_rank_fusion([[{"id": a}, {"id": b}], [{"id": b}, {"id": a}]], 5)
    assert len(rows) == 2
    assert rows[0]["rrf_score"] == pytest.approx(1 / 61 + 1 / 62)
    assert rows == reciprocal_rank_fusion([[{"id": b}, {"id": a}], [{"id": a}, {"id": b}]], 5)
    assert reciprocal_rank_fusion([[], []], 5) == []
    assert len(reciprocal_rank_fusion([[{"id": a}, {"id": a}]], 5)) == 1
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([], 0)


def test_rerank():
    hits = [{"content": "first"}, {"content": "second"}]
    assert rerank("q", hits, Reverse(), 1)[0]["content"] == "second"
    assert rerank("q", [], Reverse(), 1) == []


def test_lexical_and_hybrid_workspace_scope():
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
                a, b = Workspace(name="A"), Workspace(name="B")
                session.add_all([a, b])
                session.flush()

                def add(workspace, content, status="completed"):
                    doc = Document(
                        workspace_id=workspace.id,
                        filename="test.pdf",
                        storage_key=str(uuid4()),
                        status=status,
                    )
                    session.add(doc)
                    session.flush()
                    chunk = DocumentChunk(
                        document_id=doc.id,
                        chunk_index=0,
                        page_number=1,
                        content=content,
                        embedding=Provider().embed([content])[0],
                        embedding_model=Provider.model_id,
                    )
                    session.add(chunk)
                    session.flush()
                    return chunk.id

                good = add(a, "Zephyr invoice ZX900")
                selected = add(a, "Zephyr invoice ZX900")
                add(b, "Zephyr invoice ZX900")
                add(a, "Zephyr invoice ZX900", "failed")
                other = add(a, "Unrelated material")
                lexical_ids = {
                    row["id"] for row in lexical_search(session, a.id, "Zephyr", 10)
                }
                assert lexical_ids == {good, selected}
                assert lexical_search(session, a.id, "!!!", 10) == []
                hits = hybrid_search(session, a.id, "Zephyr", 5, Provider())
                assert {r["id"] for r in hits} == {good, selected, other}
                assert good in {row["id"] for row in hits}
                selected_document_id = session.get(DocumentChunk, selected).document_id
                scoped = hybrid_search(
                    session, a.id, "Zephyr", 5, Provider(), document_id=selected_document_id
                )
                assert {row["id"] for row in scoped} == {selected}
        finally:
            tx.rollback()
