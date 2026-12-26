from io import BytesIO

import pytest
from pypdf import PdfWriter

from app.pdf import PdfParsingError, extract_pdf_pages, normalize_text


def blank_pdf(*, encrypted: bool = False) -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    if encrypted:
        writer.encrypt("password")
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_normalize_text():
    assert normalize_text("  Hello   world\r\nnext line\n\n  Second paragraph  ") == (
        "Hello world next line\n\nSecond paragraph"
    )


def test_blank_pdf_rejected():
    with pytest.raises(PdfParsingError, match="no extractable text"):
        extract_pdf_pages(blank_pdf())


def test_encrypted_pdf_rejected():
    with pytest.raises(PdfParsingError, match="Encrypted"):
        extract_pdf_pages(blank_pdf(encrypted=True))


def test_invalid_pdf_rejected():
    with pytest.raises(PdfParsingError, match="Unable to read"):
        extract_pdf_pages(b"not a PDF")
