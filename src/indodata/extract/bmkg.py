"""BMKG TEWS public earthquake feed extractor with resilient retries."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from indodata.models import RawBmkgEarthquake

BMKG_TERKINI_URL = "https://data.bmkg.go.id/DataMKG/TEWS/gempaterkini.json"
BMKG_DIRASAKAN_URL = "https://data.bmkg.go.id/DataMKG/TEWS/gempadirasakan.json"


def build_event_key(occurred_at_utc: datetime, coordinates: str) -> str:
    """Create a deterministic canonical key across both BMKG feeds."""
    utc_str = occurred_at_utc.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    parts = [p.strip() for p in coordinates.split(",")]
    if len(parts) == 2:
        lat = f"{float(parts[0]):.2f}"
        lon = f"{float(parts[1]):.2f}"
        return f"{utc_str}_{lat}_{lon}"
    return f"{utc_str}_{coordinates.strip()}"


def parse_bmkg_feed_items(
    payload: dict[str, Any],
    source_feed: str,
) -> list[RawBmkgEarthquake]:
    """Convert raw BMKG JSON response into typed ``RawBmkgEarthquake`` models."""
    gempa_items = payload.get("Infogempa", {}).get("gempa", [])
    if isinstance(gempa_items, dict):
        gempa_items = [gempa_items]

    records: list[RawBmkgEarthquake] = []
    for item in gempa_items:
        occurred_at_utc = datetime.fromisoformat(str(item["DateTime"])).astimezone(UTC)
        coordinates = str(item["Coordinates"]).strip()
        event_key = build_event_key(occurred_at_utc, coordinates)
        canonical_json = json.dumps(item, sort_keys=True, ensure_ascii=False)
        payload_hash = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()

        records.append(
            RawBmkgEarthquake(
                event_key=event_key,
                source_feed=source_feed,  # type: ignore[arg-type]
                occurred_at_utc=occurred_at_utc,
                raw_tanggal=str(item.get("Tanggal", "")).strip(),
                raw_jam=str(item.get("Jam", "")).strip(),
                raw_coordinates=coordinates,
                raw_magnitude=str(item.get("Magnitude", "")).strip(),
                raw_kedalaman=str(item.get("Kedalaman", "")).strip(),
                raw_wilayah=str(item.get("Wilayah", "")).strip(),
                raw_potensi=item.get("Potensi"),
                raw_dirasakan=item.get("Dirasakan"),
                payload_hash=payload_hash,
                payload_json=canonical_json,
            )
        )
    return records


class BmkgExtractor:
    """Fetches recent M>=5.0 and felt earthquake feeds from BMKG TEWS."""

    def __init__(self, timeout_seconds: float = 15.0) -> None:
        self._timeout = timeout_seconds

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type(httpx.HTTPError),
        reraise=True,
    )
    def _fetch_json(self, client: httpx.Client, url: str) -> dict[str, Any]:
        response = client.get(url, headers={"Accept": "application/json"})
        response.raise_for_status()
        return response.json()

    def extract(self) -> list[RawBmkgEarthquake]:
        """Download and parse both BMKG feeds into raw records."""
        results: list[RawBmkgEarthquake] = []
        with httpx.Client(timeout=self._timeout) as client:
            terkini_json = self._fetch_json(client, BMKG_TERKINI_URL)
            dirasakan_json = self._fetch_json(client, BMKG_DIRASAKAN_URL)

        results.extend(parse_bmkg_feed_items(terkini_json, "gempaterkini"))
        results.extend(parse_bmkg_feed_items(dirasakan_json, "gempadirasakan"))
        return results
