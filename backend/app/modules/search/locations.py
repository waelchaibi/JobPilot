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
    "us": "US",
    "usa": "US",
    "united states": "US",
    "ca": "CA",
    "canada": "CA",
    "mx": "MX",
    "mexico": "MX",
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
    "US": "United States",
    "CA": "Canada",
    "MX": "Mexico",
}

# Communes commonly within ~50 km of Montpellier city centre (for radius expansion).
MONTPELLIER_NEARBY_50KM = frozenset(
    {
        "montpellier",
        "lattes",
        "perols",
        "castelnau le lez",
        "juvignac",
        "baillargues",
        "mauguio",
        "grabels",
        "clapiers",
        "jacou",
        "le crès",
        "le cres",
        "prades le lez",
        "saint jean de vedas",
        "villeneuve les maguelone",
        "palavas les flots",
        "sete",
        "nimes",
    }
)

CITY_NEARBY: dict[str, dict[int, frozenset[str]]] = {
    "montpellier": {50: MONTPELLIER_NEARBY_50KM},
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
EUROPE_CODES = {
    "FR",
    "LU",
    "DE",
    "BE",
    "CH",
    "NL",
    "GB",
    "ES",
    "IT",
    "IE",
    "PT",
    "PL",
    "AT",
}
REGION_CODES = {
    "europe": EUROPE_CODES,
    "eu": EUROPE_CODES,
    "eea": EUROPE_CODES,
    "emea": EUROPE_CODES,
    "worldwide": None,
    "anywhere": None,
}
EXCLUSIVE_REGIONS = {
    "north america",
    "latam",
    "latin america",
    "apac",
    "asia",
    "united states only",
    "us only",
    "usa only",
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


def _alias_in(blob: str, alias: str) -> bool:
    if not blob or not alias:
        return False
    return re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", blob) is not None


def mentioned_countries(location_text: str | None, country: str | None = None) -> set[str]:
    found: set[str] = set()
    coded = country_code(country)
    if coded:
        found.add(coded)
    blob = normalize_text(location_text)
    if not blob:
        return found
    for alias, code in sorted(COUNTRY_ALIASES.items(), key=lambda item: -len(item[0])):
        if _alias_in(blob, alias):
            found.add(code)
    for city, code in CITY_TO_COUNTRY.items():
        if _alias_in(blob, city):
            found.add(code)
    return found


def mentioned_regions(location_text: str | None) -> set[str]:
    blob = normalize_text(location_text)
    found: set[str] = set()
    if not blob:
        return found
    for region in list(REGION_CODES) + list(EXCLUSIVE_REGIONS) + ["remote"]:
        if _alias_in(blob, region):
            found.add(region)
    return found


def infer_country(location_text: str | None, country: str | None = None) -> str | None:
    coded = country_code(country) or country_code(location_text)
    if coded:
        return coded
    found = mentioned_countries(location_text, country)
    if len(found) == 1:
        return next(iter(found))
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


def _region_covers(region: str, country: str | None) -> bool:
    if region in {"worldwide", "anywhere"}:
        return True
    covered = REGION_CODES.get(region)
    return bool(country and covered and country in covered)


def classify_remote_eligibility(
    location_text: str | None,
    country: str | None,
    work_arrangement: str | None,
    *,
    target_country: str | None = None,
) -> str:
    """Classify how a listing's remote policy relates to a target country (e.g. FR)."""
    mentioned = mentioned_countries(location_text, country)
    regions = mentioned_regions(location_text)
    is_remote = (work_arrangement or "").lower() == "remote" or "remote" in regions
    if not is_remote:
        if not location_text and not country:
            return "location_unknown"
        return "on_site"
    if target_country and target_country in mentioned:
        return "explicit_country"
    if regions & {"worldwide", "anywhere"}:
        return "remote_worldwide"
    if target_country and mentioned and target_country not in mentioned:
        return "explicitly_unavailable"
    if target_country and any(_region_covers(region, target_country) for region in regions):
        return "remote_eu"
    if regions & EXCLUSIVE_REGIONS:
        return "explicitly_unavailable"
    blob = normalize_text(location_text)
    if not mentioned and (not regions or regions <= {"remote"} or blob in {"remote", ""}):
        return "unspecified_remote"
    if mentioned:
        return "remote_country_list"
    return "location_unknown"


def _remote_matches_target_country(
    target_country: str,
    location_text: str | None,
    country: str | None,
    work_arrangement: str | None,
) -> bool:
    eligibility = classify_remote_eligibility(
        location_text,
        country,
        work_arrangement,
        target_country=target_country,
    )
    return eligibility in {
        "explicit_country",
        "remote_eu",
        "remote_worldwide",
    }


def _expand_requested_locations(requested: list[str], radius_km: int | None) -> list[str]:
    if not radius_km or radius_km <= 0:
        return requested
    expanded = list(requested)
    for item in requested:
        parsed = parse_location_token(item)
        if parsed["kind"] != "city":
            continue
        city_key = normalize_text(str(parsed.get("value") or item))
        nearby = CITY_NEARBY.get(city_key, {})
        for limit, places in nearby.items():
            if radius_km >= limit:
                for place in places:
                    if place not in expanded:
                        expanded.append(place)
    return expanded


def location_matches(
    *,
    requested: list[str],
    location_text: str | None,
    country: str | None,
    work_arrangement: str | None = None,
    radius_km: int | None = None,
) -> bool:
    if not requested:
        return True
    requested = _expand_requested_locations(requested, radius_km)
    blob = normalize_text(" ".join(part for part in [location_text or "", country or ""] if part))
    mentioned = mentioned_countries(location_text, country)
    regions = mentioned_regions(location_text)
    for item in requested:
        parsed = parse_location_token(item)
        target_country = parsed.get("country")
        target_value = normalize_text(str(parsed.get("value") or item))
        if parsed["kind"] == "city":
            if target_value and _alias_in(blob, target_value):
                return True
            continue
        if target_country and target_country in mentioned:
            return True
        if target_value and _alias_in(blob, target_value):
            return True
        if target_country and _remote_matches_target_country(
            target_country, location_text, country, work_arrangement
        ):
            return True
        if (
            target_country
            and (work_arrangement or "").lower() != "remote"
            and "remote" not in regions
            and not mentioned
            and any(_region_covers(region, target_country) for region in regions)
        ):
            return True
    return False


def merge_location_text(left: str | None, right: str | None) -> str | None:
    if not left:
        return right
    if not right or left == right:
        return left
    codes = mentioned_countries(left) | mentioned_countries(right)
    if not codes:
        return left if len(left) >= len(right) else right
    names = [COUNTRY_NAMES[code] for code in codes if code in COUNTRY_NAMES]
    preferred = [name for name in ("France", "Luxembourg") if name in names]
    rest = sorted(name for name in names if name not in preferred)
    merged = ", ".join(preferred + rest)
    return merged[:255] if merged else left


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
