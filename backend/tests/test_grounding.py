from uuid import uuid4

import pytest

from app.grounding import build_sources, format_context


def make_hit(content="Example evidence"):
    return {
        "id": uuid4(),
        "document_id": uuid4(),
        "filename": "report.pdf",
        "page_number": 3,
        "content": content,
    }


def test_build_sources_preserves_metadata_and_order():
    hits = [make_hit("First"), make_hit("Second")]
    sources = build_sources(hits)

    assert [s.source_id for s in sources] == ["S1", "S2"]
    assert sources[0].chunk_id == hits[0]["id"]
    assert sources[0].document_id == hits[0]["document_id"]
    assert sources[0].page_number == 3
    assert "[S1] report.pdf, page 3\nFirst" in format_context(sources)


def test_duplicate_and_empty_chunks_are_skipped():
    hit = make_hit()
    sources = build_sources([hit, hit, make_hit("   ")])
    assert len(sources) == 1


def test_character_budget():
    hits = [make_hit("12345"), make_hit("67890"), make_hit("abc")]
    sources = build_sources(hits, max_chars=8)

    assert [s.content for s in sources] == ["12345", "abc"]
    assert [s.source_id for s in sources] == ["S1", "S2"]


def test_empty_context():
    assert build_sources([]) == []
    assert format_context([]) == ""


def test_invalid_budget():
    with pytest.raises(ValueError, match="max_chars"):
        build_sources([], max_chars=0)
