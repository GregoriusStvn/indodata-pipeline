"""End-to-end pipeline tests using DuckDB and mocked public API feeds."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from indodata.config import Settings
from indodata.extract.bmkg import parse_bmkg_feed_items
from indodata.extract.frankfurter import parse_frankfurter_series
from indodata.models import RawBmkgEarthquake, RawFxRate
from indodata.pipeline import IndoDataPipeline
from indodata.quality.checks import DataQualityError
from indodata.warehouse.duckdb_store import DuckDBWarehouse

FIXTURES = Path(__file__).parent / "fixtures"


class FakeBmkgExtractor:
    def __init__(self, records: list[RawBmkgEarthquake]) -> None:
        self._records = records

    def extract(self) -> list[RawBmkgEarthquake]:
        return list(self._records)


class FakeFxExtractor:
    def __init__(self, records: list[RawFxRate]) -> None:
        self._records = records
        self.calls: list[tuple[date, date]] = []

    def extract(self, start_date: date, end_date: date) -> list[RawFxRate]:
        self.calls.append((start_date, end_date))
        return list(self._records)


def _load_fixture_records() -> tuple[list[RawBmkgEarthquake], list[RawFxRate]]:
    terkini = json.loads((FIXTURES / "bmkg_terkini.json").read_text(encoding="utf-8"))
    dirasakan = json.loads((FIXTURES / "bmkg_dirasakan.json").read_text(encoding="utf-8"))
    fx_json = json.loads((FIXTURES / "frankfurter_series.json").read_text(encoding="utf-8"))

    eq = parse_bmkg_feed_items(terkini, "gempaterkini") + parse_bmkg_feed_items(
        dirasakan, "gempadirasakan"
    )
    fx = parse_frankfurter_series(fx_json)
    return eq, fx


def test_e2e_pipeline_idempotency_and_outputs(tmp_path: Path) -> None:
    eq_records, fx_records = _load_fixture_records()
    settings = Settings(
        warehouse_backend="duckdb",
        duckdb_path=tmp_path / "warehouse.duckdb",
        report_path=tmp_path / "reports" / "DAILY_REPORT.md",
        export_dir=tmp_path / "exports",
        fx_backfill_days=14,
    )

    fx_extractor = FakeFxExtractor(fx_records)
    # Run 1
    summary_1 = IndoDataPipeline(
        settings=settings,
        bmkg_extractor=FakeBmkgExtractor(eq_records),  # type: ignore[arg-type]
        fx_extractor=fx_extractor,  # type: ignore[arg-type]
    ).run()

    assert summary_1.status == "success"
    assert summary_1.quality_passed is True
    assert summary_1.earthquakes_loaded == 3
    assert summary_1.fx_loaded == 32

    # Run 2 (must be idempotent and use saved FX watermark)
    summary_2 = IndoDataPipeline(
        settings=settings,
        bmkg_extractor=FakeBmkgExtractor(eq_records),  # type: ignore[arg-type]
        fx_extractor=fx_extractor,  # type: ignore[arg-type]
    ).run()

    assert summary_2.status == "success"
    assert len(fx_extractor.calls) == 2
    # Second run used watermark (2026-12-04) minus 3-day overlap = 2026-12-01
    assert fx_extractor.calls[1][0] == date(2026, 12, 1)

    wh = DuckDBWarehouse(settings.duckdb_path)
    try:
        counts = wh.get_warehouse_counts()
        assert counts["fact_earthquakes"] == 3
        assert counts["fact_fx_rates"] == 32
        assert counts["dim_regions"] == 3

        latest_fx = wh.get_latest_fx_trends()
        assert len(latest_fx) == 4
        usd = next(row for row in latest_fx if row["currency_code"] == "USD")
        assert usd["ma_7d_idr"] is not None
        assert usd["daily_change_pct"] is not None
    finally:
        wh.close()

    assert settings.report_path.exists()
    report_text = settings.report_path.read_text(encoding="utf-8")
    assert "IndoData Pipeline" in report_text
    assert "Bangkalan, Jatim" in report_text
    assert (settings.export_dir / "fact_earthquakes.parquet").exists()
    assert (settings.export_dir / "fact_fx_rates.parquet").exists()


def test_quality_gate_fails_on_out_of_bbox_coordinates(tmp_path: Path) -> None:
    eq_records, fx_records = _load_fixture_records()
    bad_eq = eq_records[0].model_copy(
        update={
            "event_key": "20261206T000000Z_55.00_10.00",
            "raw_coordinates": "55.00,10.00",
        }
    )

    settings = Settings(
        warehouse_backend="duckdb",
        duckdb_path=tmp_path / "bad_warehouse.duckdb",
        report_path=tmp_path / "DAILY_REPORT.md",
        export_dir=tmp_path / "exports",
    )

    with pytest.raises(DataQualityError, match="valid_indonesia_bbox"):
        IndoDataPipeline(
            settings=settings,
            bmkg_extractor=FakeBmkgExtractor([bad_eq]),  # type: ignore[arg-type]
            fx_extractor=FakeFxExtractor(fx_records),  # type: ignore[arg-type]
        ).run()

    wh = DuckDBWarehouse(settings.duckdb_path)
    try:
        runs = wh.get_recent_runs(limit=1)
        assert runs[0]["status"] == "failed"
        assert runs[0]["quality_passed"] is False
    finally:
        wh.close()
