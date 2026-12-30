from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

ALLOWED_HOSTS = {
    "127.0.0.1",
    "localhost",
    "::1",
    "synthetic-portal",
    "api",
}

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
COMPOSE_HOSTS = {"synthetic-portal", "api"}


def _normalized_host(hostname: str) -> str:
    return hostname.lower().rstrip(".")


def destination_allowed(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    host = _normalized_host(parsed.hostname)
    if host not in ALLOWED_HOSTS:
        return False
    path = parsed.path or ""
    return "/synthetic-portal/" in path or path.startswith("/synthetic-portal")


def _resolved_addresses(hostname: str, port: int) -> list[str]:
    try:
        results = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError("The destination host could not be resolved.") from exc
    addresses = [result[4][0] for result in results]
    if not addresses:
        raise ValueError("The destination host could not be resolved.")
    return addresses


def assert_safe_destination(url: str) -> None:
    if not destination_allowed(url):
        raise ValueError("Execution can open only the synthetic local portal.")
    parsed = urlparse(url)
    host = _normalized_host(parsed.hostname or "")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    addresses = _resolved_addresses(host, port)
    for ip_value in addresses:
        address = ipaddress.ip_address(ip_value)
        if host in LOOPBACK_HOSTS and not address.is_loopback:
            raise ValueError("The synthetic portal host resolved outside loopback.")
        if host in COMPOSE_HOSTS and not (
            address.is_loopback or address.is_private or address.is_link_local
        ):
            raise ValueError("The synthetic portal host resolved to an unexpected address.")
        if address.is_unspecified or address.is_multicast:
            raise ValueError("The destination resolved to a blocked address.")
        if address.is_link_local and host not in COMPOSE_HOSTS:
            raise ValueError("The destination resolved to a blocked address.")
