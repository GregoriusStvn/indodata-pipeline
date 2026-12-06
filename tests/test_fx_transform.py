"""Unit tests for Frankfurter FX extraction and IDR conversion."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from indodata.extract.frankfurter import parse_frankfurter_series
from indodata.models import RawFxRate
from indodata.transform.frankfurter import transform_fx_records

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_and_transform_fx_series() -> None:
    payload = json.loads((FIXTURES / "frankfurter_series.json").read_text(encoding="utf-8"))
    raw = parse_frankfurter_series(payload)
    # 8 days * 4 currencies = 32 rows
    assert len(raw) == 32

    cleaned = transform_fx_records(raw)
    assert len(cleaned) == 32

    usd_dec04 = next(
        r for r in cleaned if r.rate_date == date(2026, 12, 4) and r.target_currency == "USD"
    )
    assert usd_dec04.idr_per_unit == Decimal("18416.2063")
    assert usd_dec04.date_key == 20261204


def test_transform_fx_rejects_non_positive_rate() -> None:
    bad = RawFxRate.model_construct(
        rate_date=date(2026, 12, 4),
        base_currency="IDR",
        target_currency="USD",
        rate_from_base=0.0,
        payload_hash="abc",
    )
    with pytest.raises(ValueError, match="Invalid FX rate <= 0"):
        transform_fx_records([bad])
