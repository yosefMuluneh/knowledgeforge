import pytest

from app.benchmark import score


def test_score_recall_and_reciprocal_rank():
    a, b, c = ("a.pdf", 0), ("b.pdf", 1), ("c.pdf", 0)
    assert score([c, a], {a, b}) == {"recall": 0.5, "reciprocal_rank": 0.5}
    assert score([a, b], {a, b}) == {"recall": 1.0, "reciprocal_rank": 1.0}
    assert score([], {a}) == {"recall": 0.0, "reciprocal_rank": 0.0}
    with pytest.raises(ValueError):
        score([a], set())
