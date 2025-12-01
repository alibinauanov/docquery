import pytest

from app.services.documents import DocumentService


def test_chunk_text_splits_with_overlap():
    svc = DocumentService()
    text = "A" * 1000
    chunks = svc._chunk_text(text, chunk_size=200, chunk_overlap=50)
    assert len(chunks) > 1
    # Ensure overlap retained
    assert chunks[0][-50:] == chunks[1][:50]


def test_chunk_text_handles_empty():
    svc = DocumentService()
    assert svc._chunk_text("", 200, 50) == []


def test_extract_text_invalid_pdf_returns_empty():
    svc = DocumentService()
    bogus = b"not-a-pdf"
    out = svc._extract_text(bogus)
    assert out == ""
