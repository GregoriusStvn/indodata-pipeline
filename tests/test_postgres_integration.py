"""PostgreSQL integration test (runs when DATABASE_URL is configured)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from indodata.config import Settings
from indodata.extract.bmkg import parse_bmkg_feed_items
from indodata.extract.frankfurter import parse_frankfurter_series
from indodata.pipeline import IndoDataPipeline
from indodata.warehouse.postgres_store import PostgresWarehouse
from tests.test_pipeline_e2e import FakeBmkgExtractor, FakeFxExtractor

FIXTURES = Path(__file__).parent / "fixtures"
DATABASE_URL = os.getenv("DATABASE_URL")


@pytest.mark.skipif(not DATABASE_URL, reason="DATABASE_URL not configured")
def test_postgres_pipeline_idempotency(tmp_path: Path) -> None:
    terkini = json.loads((FIXTURES / "bmkg_terkini.json").read_text(encoding="utf-8"))
    dirasakan = json.loads((FIXTURES / "bmkg_dirasakan.json").read_text(encoding="utf-8"))
    fx_json = json.loads((FIXTURES / "frankfurter_series.json").read_text(encoding="utf-8"))

    eq = parse_bmkg_feed_items(terkini, "gempaterkini") + parse_bmkg_feed_items(
        dirasakan, "gempadirasakan"
    )
    fx = parse_frankfurter_series(fx_json)

    assert DATABASE_URL is not None
    settings = Settings(
        warehouse_backend="postgres",
        database_url=DATABASE_URL,
        report_path=tmp_path / "DAILY_REPORT.md",
        export_dir=tmp_path / "exports",
    )

    for _ in range(2):
        summary = IndoDataPipeline(
            settings=settings,
            bmkg_extractor=FakeBmkgExtractor(eq),  # type: ignore[arg-type]
            fx_extractor=FakeFxExtractor(fx),  # type: ignore[arg-type]
        ).run()
        assert summary.status == "success"
        assert summary.quality_passed is True

    wh = PostgresWarehouse(DATABASE_URL)
    try:
        counts = wh.get_warehouse_counts()
        assert counts["fact_earthquakes"] == 3
        assert counts["fact_fx_rates"] == 32
        assert len(wh.get_latest_fx_trends()) == 4
    finally:
        wh.close()
