from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import httpx

from app.core.errors import AppError
from app.modules.jobs.canonicalize import resolve_public_addresses

MAX_FETCH_BYTES = 1_000_000
MAX_REDIRECTS = 5
FETCH_TIMEOUT_SECONDS = 10.0
USER_AGENT = "JobPilot/0.2 (manual import; untrusted content)"


@dataclass(frozen=True)
class FetchedPage:
    final_url: str
    content_type: str
    body: str
    status_code: int


def _assert_fetchable_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise AppError(400, "URL_NOT_ALLOWED", "Only public http and https URLs can be imported.")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        resolve_public_addresses(parsed.hostname, port)
    except ValueError as exc:
        raise AppError(400, "URL_NOT_ALLOWED", str(exc)) from exc


def fetch_public_url(url: str) -> FetchedPage:
    current = url
    with httpx.Client(
        follow_redirects=False,
        timeout=FETCH_TIMEOUT_SECONDS,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain;q=0.9,*/*;q=0.1"},
    ) as client:
        for _ in range(MAX_REDIRECTS + 1):
            _assert_fetchable_url(current)
            try:
                response = client.get(current)
            except httpx.HTTPError as exc:
                raise AppError(
                    422,
                    "URL_FETCH_FAILED",
                    "The job URL could not be retrieved. Paste the original description instead.",
                ) from exc

            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("location")
                if not location:
                    raise AppError(
                        422,
                        "URL_FETCH_FAILED",
                        "The job URL redirected without a destination. "
                        "Paste the original description instead.",
                    )
                current = urljoin(current, location)
                continue

            if response.status_code >= 400:
                raise AppError(
                    422,
                    "URL_FETCH_FAILED",
                    "The job URL could not be retrieved. Paste the original description instead.",
                )

            content = response.content[: MAX_FETCH_BYTES + 1]
            if len(content) > MAX_FETCH_BYTES:
                raise AppError(
                    422,
                    "URL_FETCH_TOO_LARGE",
                    "The job page is too large to import automatically. "
                    "Paste the original description instead.",
                )

            content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
            try:
                body = content.decode(response.encoding or "utf-8", errors="replace")
            except LookupError:
                body = content.decode("utf-8", errors="replace")
            return FetchedPage(
                final_url=str(response.url),
                content_type=content_type or "application/octet-stream",
                body=body,
                status_code=response.status_code,
            )

    raise AppError(
        422,
        "URL_FETCH_FAILED",
        "The job URL redirected too many times. Paste the original description instead.",
    )
