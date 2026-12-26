import pytest

from app.chunking import chunk_pages
from app.pdf import PdfPage


def test_page_local_order_and_empty_pages():
    pages = [PdfPage(1, "First page"), PdfPage(2, ""), PdfPage(3, "Third page")]
    chunks = chunk_pages(pages)
    assert [(c.chunk_index, c.page_number, c.content) for c in chunks] == [
        (0, 1, "First page"),
        (1, 3, "Third page"),
    ]


def test_overlap_and_determinism():
    pages = [PdfPage(1, "alpha beta gamma delta epsilon zeta")]
    chunks = chunk_pages(pages, chunk_size=12, overlap=6)
    assert chunks == chunk_pages(pages, chunk_size=12, overlap=6)
    assert chunks[0].content == "alpha beta"
    assert chunks[1].content.startswith("beta")
    assert chunks[-1].content.endswith("zeta")
    assert all(0 < len(c.content) <= 12 for c in chunks)


def test_long_unbroken_text_terminates():
    chunks = chunk_pages([PdfPage(1, "x" * 30)], chunk_size=10, overlap=9)
    assert chunks[-1].content == "x" * 10
    assert len(chunks) == 21


@pytest.mark.parametrize(("size", "overlap"), [(1, 0), (10, -1), (10, 10)])
def test_invalid_configuration(size, overlap):
    with pytest.raises(ValueError):
        chunk_pages([], chunk_size=size, overlap=overlap)
