"""Location helpers for search filters. Unknown stays unknown."""

from __future__ import annotations

import re
from typing import Any

COUNTRY_ALIASES: dict[str, str] = {
    "fr": "FR",
    "france": "FR",
    "lu": "LU",
    "luxembourg": "LU",
    "de": "DE",
    "germany": "DE",
    "deutschland": "DE",
    "be": "BE",
    "belgium": "BE",
    "ch": "CH",
    "switzerland": "CH",
    "nl": "NL",
    "netherlands": "NL",
    "uk": "GB",
    "gb": "GB",
    "united kingdom": "GB",
    "es": "ES",
    "spain": "ES",
    "it": "IT",
    "italy": "IT",
    "ie": "IE",
    "ireland": "IE",
    "pt": "PT",
    "portugal": "PT",
    "pl": "PL",
    "poland": "PL",
    "at": "AT",
    "austria": "AT",
}

COUNTRY_NAMES = {
    "FR": "France",
    "LU": "Luxembourg",
    "DE": "Germany",
    "BE": "Belgium",
    "CH": "Switzerland",
    "NL": "Netherlands",
    "GB": "United Kingdom",
    "ES": "Spain",
    "IT": "Italy",
    "IE": "Ireland",
    "PT": "Portugal",
    "PL": "Poland",
    "AT": "Austria",
}

CITY_TO_COUNTRY = {
    "paris": "FR",
    "lyon": "FR",
    "lille": "FR",
    "nantes": "FR",
    "toulouse": "FR",
    "bordeaux": "FR",
    "marseille": "FR",
    "puteaux": "FR",
    "nice": "FR",
    "montpellier": "FR",
    "rennes": "FR",
    "strasbourg": "FR",
    "luxembourg": "LU",
    "esch-sur-alzette": "LU",
    "berlin": "DE",
    "munich": "DE",
    "münchen": "DE",
    "hamburg": "DE",
}

REMOTE_ELIGIBILITY = {
    "europe",
    "emea",
    "eu",
    "anywhere",
    "worldwide",
    "remote",
    "eea",
}

_TOKEN = re.compile(r"[a-z0-9]+")


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(_TOKEN.findall(value.lower()))


def country_code(value: str | None) -> str | None:
    if not value:
        return None
    key = value.strip().lower()
    if key.upper() in COUNTRY_NAMES:
        return key.upper()
    return COUNTRY_ALIASES.get(key)


def infer_country(location_text: str | None, country: str | None = None) -> str | None:
    coded = country_code(country) or country_code(location_text)
    if coded:
        return coded
    blob = normalize_text(location_text)
    if not blob:
        return None
    for city, code in CITY_TO_COUNTRY.items():
        if city in blob:
            return code
    for alias, code in COUNTRY_ALIASES.items():
        if len(alias) > 2 and alias in blob:
            return code
    return None


def parse_location_token(raw: str) -> dict[str, str | None]:
    text = raw.strip()
    code = country_code(text)
    if code:
        return {"kind": "country", "value": COUNTRY_NAMES[code], "country": code}
    inferred = infer_country(text)
    country_names = (
        {normalize_text(COUNTRY_NAMES[inferred]), inferred.lower()} if inferred else set()
    )
    if inferred and normalize_text(text) not in country_names:
        return {"kind": "city", "value": text, "country": inferred}
    return {"kind": "region", "value": text, "country": inferred}


def location_matches(
    *,
    requested: list[str],
    location_text: str | None,
    country: str | None,
    work_arrangement: str | None = None,
) -> bool:
    if not requested:
        return True
    inferred = infer_country(location_text, country)
    blob = normalize_text(" ".join(part for part in [location_text or "", country or ""] if part))
    remote_ok = any(term in blob for term in REMOTE_ELIGIBILITY) or (
        (work_arrangement or "").lower() == "remote" and not inferred
    )
    for item in requested:
        parsed = parse_location_token(item)
        target_country = parsed.get("country")
        target_value = normalize_text(str(parsed.get("value") or item))
        if parsed["kind"] == "country" and inferred == target_country:
            return True
        if target_value and target_value in blob:
            return True
        if target_country and remote_ok and target_country in {"FR", "LU"}:
            return True
        if target_country and inferred is None and remote_ok:
            return True
    return False


def search_countries(locations: list[str]) -> list[str]:
    codes: list[str] = []
    for item in locations:
        parsed = parse_location_token(item)
        code = parsed.get("country")
        if code and code not in codes:
            codes.append(code)
    return codes


def as_search_payload(query: dict[str, Any]) -> dict[str, Any]:
    return dict(query or {})
