"""Page-aware extraction of text PDFs. OCR is intentionally out of scope."""

import re
from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError


class PdfParsingError(ValueError):
    """The PDF cannot be read or does not contain extractable text."""


@dataclass(frozen=True)
class PdfPage:
    page_number: int
    text: str


def normalize_text(text: str) -> str:
    """Normalize whitespace while retaining paragraph breaks."""
    paragraphs = re.split(r"\n\s*\n", text.replace("\r\n", "\n").replace("\r", "\n"))
    return "\n\n".join(
        normalized for paragraph in paragraphs if (normalized := " ".join(paragraph.split()))
    )


def extract_pdf_pages(content: bytes) -> list[PdfPage]:
    try:
        reader = PdfReader(BytesIO(content))
        if reader.is_encrypted:
            raise PdfParsingError("Encrypted PDFs are not supported")
        pages = [
            PdfPage(page_number=index, text=normalize_text(page.extract_text() or ""))
            for index, page in enumerate(reader.pages, start=1)
        ]
    except PdfReadError as exc:
        raise PdfParsingError("Unable to read PDF") from exc

    if not any(page.text for page in pages):
        raise PdfParsingError("PDF contains no extractable text")
    return pages
