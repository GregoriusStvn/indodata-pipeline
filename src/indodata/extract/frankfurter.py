"""Frankfurter API extractor for daily IDR exchange rates."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from indodata.config import DEFAULT_FX_SYMBOLS
from indodata.models import RawFxRate

FRANKFURTER_BASE_URL = "https://api.frankfurter.dev/v1"


def parse_frankfurter_series(payload: dict[str, Any]) -> list[RawFxRate]:
    """Flatten Frankfurter time-series JSON into ``RawFxRate`` rows."""
    base_currency = str(payload.get("base", "IDR")).upper()
    rates_by_date = payload.get("rates", {})
    rows: list[RawFxRate] = []

    for date_str, currency_map in sorted(rates_by_date.items()):
        parsed_date = date.fromisoformat(date_str)
        if not isinstance(currency_map, dict):
            continue
        for currency_code, value in sorted(currency_map.items()):
            rate_val = float(value)
            if rate_val <= 0:
                continue
            canonical = json.dumps(
                {
                    "date": date_str,
                    "base": base_currency,
                    "target": currency_code,
                    "rate": rate_val,
                },
                sort_keys=True,
            )
            rows.append(
                RawFxRate(
                    rate_date=parsed_date,
                    base_currency=base_currency,
                    target_currency=str(currency_code).upper(),
                    rate_from_base=rate_val,
                    payload_hash=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
                )
            )
    return rows


class FrankfurterExtractor:
    """Fetches daily IDR reference exchange rates over a date range."""

    def __init__(
        self,
        timeout_seconds: float = 15.0,
        symbols: tuple[str, ...] = DEFAULT_FX_SYMBOLS,
    ) -> None:
        self._timeout = timeout_seconds
        self._symbols = symbols

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type(httpx.HTTPError),
        reraise=True,
    )
    def _fetch_series(self, url: str, params: dict[str, str]) -> dict[str, Any]:
        with httpx.Client(timeout=self._timeout) as client:
            response = client.get(url, params=params, headers={"Accept": "application/json"})
            response.raise_for_status()
            return response.json()

    def extract(self, start_date: date, end_date: date) -> list[RawFxRate]:
        """Download daily IDR FX rates from ``start_date`` to ``end_date``."""
        if start_date > end_date:
            return []
        url = f"{FRANKFURTER_BASE_URL}/{start_date.isoformat()}..{end_date.isoformat()}"
        params = {"base": "IDR", "symbols": ",".join(self._symbols)}
        payload = self._fetch_series(url, params)
        return parse_frankfurter_series(payload)
