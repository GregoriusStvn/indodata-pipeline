"""Unit tests for BMKG earthquake parsing, enrichment, and deduplication."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from indodata.extract.bmkg import parse_bmkg_feed_items
from indodata.transform.bmkg import (
    classify_depth,
    classify_severity,
    extract_region_name,
    parse_max_mmi,
    parse_tsunami_potential,
    transform_bmkg_records,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_region_name_extraction() -> None:
    assert extract_region_name("89 km TimurLaut BANGKALAN-JATIM") == "Bangkalan, Jatim"
    assert (
        extract_region_name("Pusat gempa berada di darat 22 km tenggara Kab. Bandung")
        == "Kab. Bandung"
    )
    assert (
        extract_region_name("Pusat gempa berada di laut 89 km timur laut Bangkalan")
        == "Bangkalan"
    )


def test_mmi_and_tsunami_parsing() -> None:
    assert parse_max_mmi("III Kab. Badung, II Kota Denpasar") == 3
    assert parse_max_mmi("IV Pangalengan, III Soreang") == 4
    assert parse_max_mmi(None) is None
    assert parse_tsunami_potential("Tidak berpotensi tsunami") is False
    assert parse_tsunami_potential("Berpotensi tsunami untuk diteruskan") is True


def test_classifications() -> None:
    assert classify_depth(Decimal("18")) == "shallow"
    assert classify_depth(Decimal("150")) == "intermediate"
    assert classify_depth(Decimal("595")) == "deep"

    assert classify_severity(Decimal("3.8")) == "minor"
    assert classify_severity(Decimal("4.2")) == "light"
    assert classify_severity(Decimal("5.1")) == "moderate"
    assert classify_severity(Decimal("6.1")) == "strong"
    assert classify_severity(Decimal("7.3")) == "major"


def test_merge_and_deduplicate_bmkg_feeds() -> None:
    terkini = json.loads((FIXTURES / "bmkg_terkini.json").read_text(encoding="utf-8"))
    dirasakan = json.loads((FIXTURES / "bmkg_dirasakan.json").read_text(encoding="utf-8"))

    raw = parse_bmkg_feed_items(terkini, "gempaterkini") + parse_bmkg_feed_items(
        dirasakan, "gempadirasakan"
    )
    assert len(raw) == 4

    cleaned = transform_bmkg_records(raw)
    # One event overlaps between terkini and dirasakan -> 3 unique events
    assert len(cleaned) == 3

    by_key = {eq.event_key: eq for eq in cleaned}
    merged = by_key["20261206T060318Z_-6.25_113.07"]
    assert merged.source_feeds == "gempadirasakan,gempaterkini"
    assert merged.region_name == "Bangkalan, Jatim"
    assert merged.max_mmi == 3
    assert merged.tsunami_potential is False
    assert merged.depth_category == "deep"

    tsunami_event = by_key["20261204T141500Z_-8.42_115.65"]
    assert tsunami_event.tsunami_potential is True
    assert tsunami_event.severity_level == "strong"
