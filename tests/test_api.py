"""Integration tests for the FastAPI analytics endpoints."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from indodata.api.app import create_app
from indodata.config import Settings
from indodata.extract.bmkg import parse_bmkg_feed_items
from indodata.extract.frankfurter import parse_frankfurter_series
from indodata.pipeline import IndoDataPipeline
from tests.test_pipeline_e2e import FakeBmkgExtractor, FakeFxExtractor

FIXTURES = Path(__file__).parent / "fixtures"


def _seed_warehouse(tmp_path: Path) -> Settings:
    terkini = json.loads((FIXTURES / "bmkg_terkini.json").read_text(encoding="utf-8"))
    dirasakan = json.loads((FIXTURES / "bmkg_dirasakan.json").read_text(encoding="utf-8"))
    fx_json = json.loads((FIXTURES / "frankfurter_series.json").read_text(encoding="utf-8"))

    eq = parse_bmkg_feed_items(terkini, "gempaterkini") + parse_bmkg_feed_items(
        dirasakan, "gempadirasakan"
    )
    fx = parse_frankfurter_series(fx_json)

    settings = Settings(
        warehouse_backend="duckdb",
        duckdb_path=tmp_path / "api_test.duckdb",
        report_path=tmp_path / "DAILY_REPORT.md",
        export_dir=tmp_path / "exports",
    )
    IndoDataPipeline(
        settings=settings,
        bmkg_extractor=FakeBmkgExtractor(eq),  # type: ignore[arg-type]
        fx_extractor=FakeFxExtractor(fx),  # type: ignore[arg-type]
    ).run()
    return settings


def test_api_endpoints(tmp_path: Path) -> None:
    settings = _seed_warehouse(tmp_path)
    client = TestClient(create_app(settings=settings))

    root = client.get("/")
    assert root.status_code == 200
    assert root.json()["docs"] == "/docs"

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["counts"]["fact_earthquakes"] == 3

    runs = client.get("/api/v1/runs")
    assert runs.status_code == 200
    assert runs.json()["count"] == 1

    eq_all = client.get("/api/v1/earthquakes?min_magnitude=5.0")
    assert eq_all.status_code == 200
    assert eq_all.json()["count"] == 2

    eq_bad_filter = client.get("/api/v1/earthquakes?depth_category=invalid")
    assert eq_bad_filter.status_code == 400

    summary = client.get("/api/v1/earthquakes/summary")
    assert summary.status_code == 200
    assert summary.json()["count"] == 3

    fx_latest = client.get("/api/v1/fx/latest")
    assert fx_latest.status_code == 200
    assert fx_latest.json()["count"] == 4

    fx_usd = client.get("/api/v1/fx/history/usd?limit=5")
    assert fx_usd.status_code == 200
    assert fx_usd.json()["currency"] == "USD"
    assert fx_usd.json()["count"] == 5

    fx_missing = client.get("/api/v1/fx/history/ZZZ")
    assert fx_missing.status_code == 404
