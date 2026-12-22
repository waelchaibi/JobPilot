import pytest
from pydantic import ValidationError

from app.modules.jobs.canonicalize import (
    canonicalize_url,
    extract_html_listing,
    hash_description,
    is_public_ip,
)
from app.modules.jobs.schemas import JobImportRequest, JobPatch


def test_canonicalize_url_strips_tracking_and_default_port() -> None:
    assert (
        canonicalize_url("HTTPS://Jobs.Example.COM:443/roles/data-engineer/?utm_source=x&b=2&a=1")
        == "https://jobs.example.com/roles/data-engineer?a=1&b=2"
    )


def test_canonicalize_url_rejects_non_http() -> None:
    with pytest.raises(ValueError):
        canonicalize_url("file:///etc/passwd")


def test_hash_description_is_stable_and_preserves_input() -> None:
    text = "Original listing text.\nKeep this exact."
    assert hash_description(text) == hash_description(text)
    assert hash_description(text) != hash_description(text + " ")


def test_html_extraction_keeps_visible_text_and_title() -> None:
    title, text = extract_html_listing(
        "<html><head><title>Data Engineer</title>"
        "<script>alert(1)</script></head>"
        "<body><h1>Data Engineer</h1><p>Build pipelines.</p></body></html>"
    )
    assert title == "Data Engineer"
    assert "Build pipelines." in text
    assert "alert(1)" not in text


def test_private_addresses_are_not_public() -> None:
    assert is_public_ip("8.8.8.8")
    assert not is_public_ip("127.0.0.1")
    assert not is_public_ip("10.0.0.5")
    assert not is_public_ip("169.254.169.254")


def test_import_requires_url_or_text() -> None:
    with pytest.raises(ValidationError):
        JobImportRequest()


def test_import_rejects_blank_text() -> None:
    with pytest.raises(ValidationError):
        JobImportRequest(text="   ")


def test_patch_strips_optional_fields() -> None:
    payload = JobPatch(title="  Data Engineer  ")
    assert payload.title == "Data Engineer"
