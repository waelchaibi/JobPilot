import pytest

from app.core.errors import AppError
from app.modules.documents.storage import sanitize_filename, validate_upload


def test_sanitize_filename_strips_paths_and_unsafe_characters() -> None:
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("My CV (final).pdf") == "My_CV_final_.pdf"


def test_pdf_upload_requires_magic_bytes() -> None:
    with pytest.raises(AppError) as exc:
        validate_upload(
            filename="cv.pdf",
            mime_type="application/pdf",
            payload=b"not-a-pdf",
            max_bytes=1000,
        )
    assert exc.value.detail["code"] == "UNSUPPORTED_DOCUMENT_TYPE"


def test_text_upload_accepts_utf8() -> None:
    name, mime = validate_upload(
        filename="notes.md",
        mime_type="text/markdown",
        payload=b"# Candidate notes\n",
        max_bytes=1000,
    )
    assert name == "notes.md"
    assert mime == "text/markdown"
