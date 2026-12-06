"""Typed Pydantic v2 domain models across Bronze, Silver, Gold, and Meta layers."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RawBmkgEarthquake(BaseModel):
    """Raw earthquake item extracted from BMKG TEWS JSON feeds."""

    model_config = ConfigDict(extra="ignore")

    event_key: str
    source_feed: Literal["gempaterkini", "gempadirasakan"]
    occurred_at_utc: datetime
    raw_tanggal: str
    raw_jam: str
    raw_coordinates: str
    raw_magnitude: str
    raw_kedalaman: str
    raw_wilayah: str
    raw_potensi: str | None = None
    raw_dirasakan: str | None = None
    payload_hash: str
    payload_json: str


class CleanEarthquake(BaseModel):
    """Cleaned, normalized, and enriched earthquake record (Silver / Gold)."""

    event_key: str
    date_key: int
    occurred_at_utc: datetime
    occurred_date_wib: date
    latitude: Decimal
    longitude: Decimal
    magnitude: Decimal
    depth_km: Decimal
    depth_category: Literal["shallow", "intermediate", "deep"]
    severity_level: Literal["minor", "light", "moderate", "strong", "major"]
    region_key: str
    region_name: str
    raw_region: str
    tsunami_potential: bool
    felt_report: str | None = None
    max_mmi: int | None = None
    source_feeds: str


class RawFxRate(BaseModel):
    """Raw daily exchange rate record extracted from Frankfurter."""

    rate_date: date
    base_currency: str = "IDR"
    target_currency: str
    rate_from_base: float = Field(gt=0)
    payload_hash: str


class CleanFxRate(BaseModel):
    """Cleaned exchange rate record with derived IDR per foreign unit."""

    date_key: int
    rate_date: date
    base_currency: str = "IDR"
    target_currency: str
    rate_from_idr: float = Field(gt=0)
    idr_per_unit: Decimal = Field(gt=0)


class QualityCheckResult(BaseModel):
    """Outcome of a single automated data quality check."""

    check_id: str
    run_id: str
    check_name: str
    dataset: Literal["earthquakes", "fx_rates"]
    passed: bool
    failed_count: int = 0
    details: str
    checked_at: datetime


class EtlRunSummary(BaseModel):
    """Execution summary for one pipeline run."""

    run_id: str
    started_at: datetime
    finished_at: datetime | None = None
    status: Literal["running", "success", "failed"]
    backend: str
    earthquakes_extracted: int = 0
    earthquakes_loaded: int = 0
    fx_extracted: int = 0
    fx_loaded: int = 0
    quality_passed: bool | None = None
    error_message: str | None = None
