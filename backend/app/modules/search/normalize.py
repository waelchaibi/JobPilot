"""Normalize connector listings without inventing missing fields."""

from __future__ import annotations

import hashlib
import re
from html.parser import HTMLParser

from app.modules.search.locations import infer_country
from app.modules.sources.protocol import NormalizedJobListing

_NON_ALNUM = re.compile(r"[^a-z0-9+#]+")


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._chunks: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, _attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript"}:
            self._skip += 1
        if tag in {"p", "div", "br", "li", "h1", "h2", "h3", "tr"}:
            self._chunks.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self._chunks.append(data)

    def text(self) -> str:
        return " ".join("".join(self._chunks).split())


def plain_text(value: str | None) -> str:
    if not value:
        return ""
    if "<" not in value:
        return " ".join(value.split())
    parser = _TextExtractor()
    parser.feed(value)
    parser.close()
    return parser.text() or " ".join(value.split())


def normalize_token(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(_NON_ALNUM.sub(" ", value.lower()).split())


def listing_fingerprint(listing: NormalizedJobListing) -> str | None:
    company = normalize_token(listing.company_name)
    title = normalize_token(listing.title)
    location = normalize_token(listing.location_text or listing.country)
    if not company or not title:
        return None
    payload = f"{company}|{title}|{location}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def description_tokens(description: str | None) -> set[str]:
    return {token for token in normalize_token(plain_text(description)).split() if len(token) > 2}


def description_similarity(left: str | None, right: str | None) -> float:
    a = description_tokens(left)
    b = description_tokens(right)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _clip(value: str | None, limit: int) -> str | None:
    if not value:
        return None
    text = value.strip()
    if not text:
        return None
    return text[:limit]


def normalize_listing(listing: NormalizedJobListing) -> NormalizedJobListing:
    country = listing.country
    if not country and listing.location_text and "," not in listing.location_text:
        country = infer_country(listing.location_text, listing.country)
    if country:
        country = country.upper()[:8]
    location_text = listing.location_text.strip() if listing.location_text else None
    salary_min = listing.salary_min if listing.salary_min and listing.salary_min > 0 else None
    salary_max = listing.salary_max if listing.salary_max and listing.salary_max > 0 else None
    return listing.model_copy(
        update={
            "title": _clip(listing.title, 500),
            "company_name": _clip(listing.company_name, 255),
            "location_text": _clip(location_text, 255),
            "country": country,
            "work_arrangement": _clip(listing.work_arrangement, 50),
            "contract_type": _clip(listing.contract_type, 50),
            "seniority": _clip(listing.seniority, 50),
            "salary_min": salary_min,
            "salary_max": salary_max,
            "salary_currency": _clip(listing.salary_currency, 3),
            "salary_period": _clip(listing.salary_period, 20),
            "external_id": _clip(listing.external_id, 255),
            "url": _clip(listing.url, 2048),
            "description": listing.description.strip() if listing.description else None,
        }
    )
