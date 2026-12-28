from unittest.mock import Mock
from uuid import uuid4

import pytest

from app.answers import ABSTENTION, generate_answer
from app.grounding import Source


@pytest.fixture
def sources():
    return [
        Source(
            source_id="S1",
            chunk_id=uuid4(),
            document_id=uuid4(),
            filename="report.pdf",
            page_number=2,
            content="Revenue increased by 15%.",
        )
    ]


def test_grounded_answer(sources):
    provider = Mock()
    provider.generate.return_value = "Revenue increased by 15% [S1]."

    result = generate_answer("How did revenue change?", sources, provider)

    assert not result.abstained
    assert result.citations == sources
    assert "[S1]" in provider.generate.call_args.kwargs["user"]
    assert "Do not abstain" in provider.generate.call_args.kwargs["user"]


def test_no_sources_skips_llm():
    provider = Mock()

    result = generate_answer("What happened?", [], provider)

    assert result.abstained
    assert result.answer == ABSTENTION
    assert result.citations == []
    provider.generate.assert_not_called()


def test_insufficient_evidence(sources):
    provider = Mock()
    provider.generate.return_value = "INSUFFICIENT_EVIDENCE"

    result = generate_answer("Who founded the company?", sources, provider)

    assert result.abstained
    assert result.citations == []


@pytest.mark.parametrize(
    "answer",
    [
        "Revenue grew.",
        "Revenue grew [S2].",
        "Revenue grew 【S2】.",
    ],
)
def test_invalid_citations_return_safe_abstention(sources, answer):
    provider = Mock()
    provider.generate.return_value = answer

    result = generate_answer("What changed?", sources, provider)

    assert result.abstained
    assert result.answer == ABSTENTION
    assert result.citations == []
    assert provider.generate.call_count == 2


def test_retries_invalid_citations_with_allowed_source_ids(sources):
    provider = Mock()
    provider.generate.side_effect = [
        "Revenue increased by 15% [S4].",
        "Revenue increased by 15% [S1].",
    ]

    result = generate_answer("How did revenue change?", sources, provider)

    assert not result.abstained
    assert result.answer == "Revenue increased by 15% [S1]."
    assert result.citations == sources
    assert provider.generate.call_count == 2
    assert "Allowed citation IDs: S1" in provider.generate.call_args_list[0].kwargs["user"]
    retry_prompt = provider.generate.call_args_list[1].kwargs["system"]
    assert "valid citations" in retry_prompt
    assert "Generate the answer again" in retry_prompt


def test_retries_answer_without_citations(sources):
    provider = Mock()
    provider.generate.side_effect = [
        "Revenue increased by 15%.",
        "Revenue increased by 15% [S1].",
    ]

    result = generate_answer("How did revenue change?", sources, provider)

    assert result.answer.endswith("[S1].")
    assert result.citations == sources


def test_accepts_grouped_citation_ids():
    sources = [
        Source(
            source_id="S1",
            chunk_id=uuid4(),
            document_id=uuid4(),
            filename="report-a.pdf",
            page_number=1,
            content="Revenue increased.",
        ),
        Source(
            source_id="S2",
            chunk_id=uuid4(),
            document_id=uuid4(),
            filename="report-b.pdf",
            page_number=3,
            content="Costs decreased.",
        ),
    ]
    provider = Mock()
    provider.generate.return_value = "Revenue increased while costs decreased [S1, S2]."

    result = generate_answer("Summarize the results.", sources, provider)

    assert result.answer.endswith("[S1, S2].")
    assert result.citations == sources
    provider.generate.assert_called_once()



def test_accepts_unicode_corner_bracket_citations(sources):
    provider = Mock()
    provider.generate.return_value = (
        "Aster Analytics is headquartered in Addis Ababa, Ethiopia【S1】."
    )

    result = generate_answer("Where is Aster Analytics headquartered?", sources, provider)

    assert not result.abstained
    assert result.answer.endswith("【S1】.")
    assert result.citations == sources
    provider.generate.assert_called_once()
