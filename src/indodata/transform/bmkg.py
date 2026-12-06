"""Transformations and deduplication for BMKG earthquake feeds."""

from __future__ import annotations

import re
from datetime import timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Literal

from indodata.models import CleanEarthquake, RawBmkgEarthquake

WIB_TZ = timezone(timedelta(hours=7))

_ROMAN_MMI = {
    "I": 1,
    "II": 2,
    "III": 3,
    "IV": 4,
    "V": 5,
    "VI": 6,
    "VII": 7,
    "VIII": 8,
    "IX": 9,
    "X": 10,
    "XI": 11,
    "XII": 12,
}

_ROMAN_PATTERN = re.compile(r"\b(XII|XI|IX|X|VIII|VII|VI|IV|V|III|II|I)\b")
_DIR_PREFIX_PATTERN = re.compile(
    r"^(?:pusat gempa berada di (?:laut|darat)\s+)?"
    r"(?:\d+(?:[.,]\d+)?\s*km\s+"
    r"(?:timur\s+laut|tenggara|barat\s+daya|barat\s+laut|"
    r"timurlaut|baratdaya|baratlaut|utara|selatan|timur|barat)\s+)?",
    re.IGNORECASE,
)


def parse_coordinates(raw_coordinates: str) -> tuple[Decimal, Decimal]:
    """Parse BMKG ``lat,lon`` string into Decimal coordinates."""
    parts = [p.strip() for p in raw_coordinates.split(",")]
    if len(parts) != 2:
        raise ValueError(f"Invalid BMKG coordinates: {raw_coordinates!r}")
    return Decimal(parts[0]).quantize(Decimal("0.0001")), Decimal(parts[1]).quantize(
        Decimal("0.0001")
    )


def parse_depth_km(raw_kedalaman: str) -> Decimal:
    """Parse depth text like ``'595 km'`` into numeric kilometers."""
    match = re.search(r"(\d+(?:[.,]\d+)?)", raw_kedalaman)
    if not match:
        raise ValueError(f"Invalid BMKG depth: {raw_kedalaman!r}")
    return Decimal(match.group(1).replace(",", ".")).quantize(Decimal("0.01"))


def parse_magnitude(raw_magnitude: str) -> Decimal:
    """Parse BMKG magnitude string into Decimal(4,2)."""
    try:
        return Decimal(raw_magnitude.strip().replace(",", ".")).quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise ValueError(f"Invalid BMKG magnitude: {raw_magnitude!r}") from exc


def classify_depth(depth_km: Decimal) -> Literal["shallow", "intermediate", "deep"]:
    """Classify hypocenter depth using USGS/BMKG standard thresholds."""
    if depth_km < Decimal("70"):
        return "shallow"
    if depth_km <= Decimal("300"):
        return "intermediate"
    return "deep"


def classify_severity(
    magnitude: Decimal,
) -> Literal["minor", "light", "moderate", "strong", "major"]:
    """Classify earthquake magnitude severity."""
    if magnitude < Decimal("4.0"):
        return "minor"
    if magnitude < Decimal("5.0"):
        return "light"
    if magnitude < Decimal("6.0"):
        return "moderate"
    if magnitude < Decimal("7.0"):
        return "strong"
    return "major"


def parse_tsunami_potential(raw_potensi: str | None) -> bool:
    """Return True when BMKG marks potential tsunami hazard."""
    if not raw_potensi:
        return False
    lowered = raw_potensi.strip().lower()
    if "tidak berpotensi" in lowered:
        return False
    return "berpotensi tsunami" in lowered or "peringatan dini tsunami" in lowered


def parse_max_mmi(raw_dirasakan: str | None) -> int | None:
    """Extract highest MMI Roman numeral (I-XII) from felt report text."""
    if not raw_dirasakan:
        return None
    matches = _ROMAN_PATTERN.findall(raw_dirasakan.upper())
    if not matches:
        return None
    return max(_ROMAN_MMI[token] for token in matches)


def extract_region_name(raw_wilayah: str) -> str:
    """Normalize BMKG region description into a clean region label."""
    cleaned = _DIR_PREFIX_PATTERN.sub("", raw_wilayah.strip())
    cleaned = re.sub(r"\s*-\s*", ", ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.-")
    if not cleaned:
        cleaned = raw_wilayah.strip()

    tokens = []
    for word in cleaned.split():
        lower = word.lower().rstrip(",")
        suffix = "," if word.endswith(",") else ""
        if lower in {"kab", "kab."}:
            tokens.append(f"Kab.{suffix}")
        elif lower in {"kota", "kep", "kep."}:
            tokens.append(f"{lower.capitalize()}{suffix}")
        elif len(lower) <= 3 and word.isupper():
            tokens.append(f"{word.upper()}")
        else:
            tokens.append(f"{lower.capitalize()}{suffix}")
    return " ".join(tokens)


def slugify_region(region_name: str) -> str:
    """Generate deterministic URL/key-safe identifier for a region."""
    slug = re.sub(r"[^a-z0-9]+", "-", region_name.lower()).strip("-")
    return slug or "unknown-region"


def transform_bmkg_records(raw_records: list[RawBmkgEarthquake]) -> list[CleanEarthquake]:
    """Deduplicate, merge feeds by ``event_key``, and transform into Silver/Gold records."""
    grouped: dict[str, list[RawBmkgEarthquake]] = {}
    for rec in raw_records:
        grouped.setdefault(rec.event_key, []).append(rec)

    cleaned: list[CleanEarthquake] = []
    for event_key, items in grouped.items():
        # Prefer gempaterkini as primary metadata source because it usually has province tags
        items_sorted = sorted(items, key=lambda r: 0 if r.source_feed == "gempaterkini" else 1)
        primary = items_sorted[0]

        potensi = next((r.raw_potensi for r in items_sorted if r.raw_potensi), None)
        dirasakan = next((r.raw_dirasakan for r in items_sorted if r.raw_dirasakan), None)
        feeds = ",".join(sorted({r.source_feed for r in items_sorted}))

        lat, lon = parse_coordinates(primary.raw_coordinates)
        mag = parse_magnitude(primary.raw_magnitude)
        depth_km = parse_depth_km(primary.raw_kedalaman)
        region_name = extract_region_name(primary.raw_wilayah)
        occurred_wib = primary.occurred_at_utc.astimezone(WIB_TZ).date()

        cleaned.append(
            CleanEarthquake(
                event_key=event_key,
                date_key=int(occurred_wib.strftime("%Y%m%d")),
                occurred_at_utc=primary.occurred_at_utc,
                occurred_date_wib=occurred_wib,
                latitude=lat,
                longitude=lon,
                magnitude=mag,
                depth_km=depth_km,
                depth_category=classify_depth(depth_km),
                severity_level=classify_severity(mag),
                region_key=slugify_region(region_name),
                region_name=region_name,
                raw_region=primary.raw_wilayah,
                tsunami_potential=parse_tsunami_potential(potensi),
                felt_report=dirasakan.strip() if dirasakan else None,
                max_mmi=parse_max_mmi(dirasakan),
                source_feeds=feeds,
            )
        )

    cleaned.sort(key=lambda item: item.occurred_at_utc, reverse=True)
    return cleaned
