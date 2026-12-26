"""Deterministic, page-local character chunking for extracted PDF text."""

from dataclasses import dataclass

from app.pdf import PdfPage


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    page_number: int
    content: str


def chunk_pages(
    pages: list[PdfPage], *, chunk_size: int = 1200, overlap: int = 200
) -> list[TextChunk]:
    """Split each page independently, preferring word boundaries.

    Size and overlap are measured in characters, not model tokens.
    """
    if chunk_size < 2 or not 0 <= overlap < chunk_size:
        raise ValueError("Require chunk_size >= 2 and 0 <= overlap < chunk_size")

    chunks: list[TextChunk] = []
    for page in pages:
        text = page.text.strip()
        start = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            if end < len(text):
                boundary = text.rfind(" ", start + max(1, chunk_size // 2), end + 1)
                if boundary != -1:
                    end = boundary
            content = text[start:end].strip()
            if content:
                chunks.append(TextChunk(len(chunks), page.page_number, content))
            if end == len(text):
                break
            next_start = max(start + 1, end - overlap)
            # Prefer a word boundary for the overlap when possible.
            if next_start > 0 and text[next_start - 1] != " ":
                space = text.find(" ", next_start, end)
                if space != -1:
                    next_start = space + 1
            while next_start < len(text) and text[next_start].isspace():
                next_start += 1
            start = next_start
    return chunks
