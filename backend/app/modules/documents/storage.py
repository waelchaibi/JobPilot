from __future__ import annotations

import re
import uuid
from pathlib import Path

from app.config import get_settings
from app.core.errors import AppError

SAFE_FILENAME = re.compile(r"[^A-Za-z0-9._-]+")
ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md"}
ALLOWED_MIME_TYPES = {
    "application/pdf",
    "text/plain",
    "text/markdown",
    "text/x-markdown",
}
PDF_MAGIC = b"%PDF"
MAX_EXTRACTED_CHARS = 20_000


def storage_root() -> Path:
    configured = Path(get_settings().document_storage_dir).expanduser()
    if configured.is_absolute():
        root = configured
    else:
        repo_root = Path(__file__).resolve().parents[4]
        root = repo_root / configured
    root.mkdir(parents=True, exist_ok=True)
    try:
        root.chmod(0o700)
    except OSError:
        pass
    return root.resolve()


def sanitize_filename(filename: str | None) -> str:
    raw = (filename or "upload").strip() or "upload"
    name = Path(raw).name
    cleaned = SAFE_FILENAME.sub("_", name).strip("._")
    return cleaned[:255] or "upload"


def extension_for(filename: str, mime_type: str | None) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix in ALLOWED_EXTENSIONS:
        return suffix
    if mime_type == "application/pdf":
        return ".pdf"
    if mime_type in {"text/markdown", "text/x-markdown"}:
        return ".md"
    if mime_type == "text/plain":
        return ".txt"
    raise AppError(415, "UNSUPPORTED_DOCUMENT_TYPE", "Upload a PDF, plain text, or Markdown file.")


def validate_upload(
    *, filename: str, mime_type: str | None, payload: bytes, max_bytes: int
) -> tuple[str, str]:
    if not payload:
        raise AppError(422, "EMPTY_DOCUMENT", "The uploaded file is empty.")
    if len(payload) > max_bytes:
        raise AppError(413, "DOCUMENT_TOO_LARGE", "The uploaded file exceeds the size limit.")
    safe_name = sanitize_filename(filename)
    extension = extension_for(safe_name, mime_type)
    detected_mime = mime_type or ""
    if extension == ".pdf":
        if not payload.startswith(PDF_MAGIC):
            raise AppError(
                415, "UNSUPPORTED_DOCUMENT_TYPE", "The uploaded file is not a valid PDF."
            )
        detected_mime = "application/pdf"
    else:
        if b"\x00" in payload:
            raise AppError(
                415,
                "UNSUPPORTED_DOCUMENT_TYPE",
                "The uploaded text file contains binary data.",
            )
        try:
            payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise AppError(
                415,
                "UNSUPPORTED_DOCUMENT_TYPE",
                "The uploaded text file must be valid UTF-8.",
            ) from exc
        detected_mime = "text/markdown" if extension == ".md" else "text/plain"
    if detected_mime not in ALLOWED_MIME_TYPES and extension not in ALLOWED_EXTENSIONS:
        raise AppError(
            415, "UNSUPPORTED_DOCUMENT_TYPE", "Upload a PDF, plain text, or Markdown file."
        )
    return safe_name, detected_mime


def new_storage_key(extension: str) -> str:
    return f"{uuid.uuid4().hex}{extension}"


def write_bytes(storage_key: str, payload: bytes) -> Path:
    if "/" in storage_key or "\\" in storage_key or storage_key in {".", ".."}:
        raise AppError(500, "INVALID_STORAGE_KEY", "The document storage key is invalid.")
    path = storage_root() / storage_key
    path.write_bytes(payload)
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return path


def read_bytes(storage_key: str) -> bytes:
    if "/" in storage_key or "\\" in storage_key:
        raise AppError(500, "INVALID_STORAGE_KEY", "The document storage key is invalid.")
    path = storage_root() / storage_key
    if not path.is_file():
        raise AppError(404, "DOCUMENT_FILE_NOT_FOUND", "The stored document file was not found.")
    resolved = path.resolve()
    if storage_root() not in resolved.parents and resolved != storage_root():
        raise AppError(404, "DOCUMENT_FILE_NOT_FOUND", "The stored document file was not found.")
    return path.read_bytes()


def extract_text(payload: bytes, mime_type: str) -> str | None:
    if mime_type in {"text/plain", "text/markdown", "text/x-markdown"}:
        return payload.decode("utf-8")[:MAX_EXTRACTED_CHARS]
    if mime_type == "application/pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            return None
        try:
            from io import BytesIO

            reader = PdfReader(BytesIO(payload))
            pages = []
            for page in reader.pages:
                pages.append(page.extract_text() or "")
            text = "\n".join(pages).strip()
            return text[:MAX_EXTRACTED_CHARS] if text else None
        except Exception:
            return None
    return None
