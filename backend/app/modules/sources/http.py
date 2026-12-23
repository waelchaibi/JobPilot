import ipaddress
import logging
import socket
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from app.modules.sources.protocol import ConnectorError

# Connector hosts are allowlisted. Block destinations that SSRF typically targets.
_BLOCKED_NETWORKS = (
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
)

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_SECONDS = 15.0
MAX_FETCH_BYTES = 5_000_000
MAX_REDIRECTS = 3
USER_AGENT = "JobPilot/0.5 (personal job discovery; permitted official API)"
RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}


def _assert_allowed_url(url: str, allowed_hosts: set[str]) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ConnectorError("URL_NOT_ALLOWED", "Connectors may only fetch permitted https URLs.")
    host = parsed.hostname.lower().rstrip(".")
    if host not in allowed_hosts:
        raise ConnectorError(
            "URL_NOT_ALLOWED", "The connector refused a host outside its allowlist."
        )
    port = parsed.port or 443
    try:
        _resolve_connector_addresses(host, port)
    except ValueError as exc:
        raise ConnectorError("URL_NOT_ALLOWED", str(exc)) from exc


def _is_blocked_address(value: str) -> bool:
    address = ipaddress.ip_address(value)
    return any(address in network for network in _BLOCKED_NETWORKS)


def _resolve_connector_addresses(hostname: str, port: int) -> list[str]:
    try:
        results = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError("The URL host could not be resolved.") from exc
    addresses: list[str] = []
    for result in results:
        ip_value = result[4][0]
        if _is_blocked_address(ip_value):
            raise ValueError("The connector host resolved to a blocked address.")
        addresses.append(ip_value)
    if not addresses:
        raise ValueError("The URL host could not be resolved.")
    return addresses


def fetch_json(
    url: str,
    *,
    allowed_hosts: set[str],
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    max_retries: int = 3,
    client: httpx.Client | None = None,
) -> Any:
    owns_client = client is None
    http = client or httpx.Client(
        follow_redirects=False,
        timeout=timeout_seconds,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    try:
        last_error: ConnectorError | None = None
        for attempt in range(1, max_retries + 1):
            try:
                return _get_json_once(http, url, allowed_hosts)
            except ConnectorError as exc:
                last_error = exc
                if not exc.retryable or attempt >= max_retries:
                    raise
                delay = min(2 ** (attempt - 1), 8)
                logger.info(
                    "Retrying connector fetch after %s (attempt %s/%s)",
                    exc.code,
                    attempt,
                    max_retries,
                )
                time.sleep(delay)
        if last_error is not None:
            raise last_error
        raise ConnectorError("FETCH_FAILED", "The source request failed.")
    finally:
        if owns_client:
            http.close()


def _get_json_once(client: httpx.Client, url: str, allowed_hosts: set[str]) -> Any:
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        _assert_allowed_url(current, allowed_hosts)
        try:
            response = client.get(current)
        except httpx.TimeoutException as exc:
            raise ConnectorError(
                "FETCH_TIMEOUT", "The source request timed out.", retryable=True
            ) from exc
        except httpx.HTTPError as exc:
            raise ConnectorError(
                "FETCH_FAILED", "The source could not be reached.", retryable=True
            ) from exc

        if response.status_code in {301, 302, 303, 307, 308}:
            location = response.headers.get("location")
            if not location:
                raise ConnectorError("FETCH_FAILED", "The source redirected without a destination.")
            current = str(response.url.join(location))
            continue

        if response.status_code == 429:
            retry_after = response.headers.get("retry-after")
            if retry_after and retry_after.isdigit():
                time.sleep(min(int(retry_after), 30))
            raise ConnectorError(
                "RATE_LIMITED", "The source rate-limited the request.", retryable=True
            )

        if response.status_code in RETRYABLE_STATUS:
            raise ConnectorError(
                "FETCH_FAILED",
                f"The source returned HTTP {response.status_code}.",
                retryable=True,
            )
        if response.status_code >= 400:
            raise ConnectorError(
                "FETCH_FAILED",
                f"The source returned HTTP {response.status_code}.",
            )

        content = response.content[: MAX_FETCH_BYTES + 1]
        if len(content) > MAX_FETCH_BYTES:
            raise ConnectorError("FETCH_TOO_LARGE", "The source response was too large to ingest.")
        try:
            return response.json()
        except ValueError as exc:
            raise ConnectorError(
                "INVALID_PAYLOAD", "The source did not return valid JSON."
            ) from exc

    raise ConnectorError("FETCH_FAILED", "The source redirected too many times.")
