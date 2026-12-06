<div align="center">

# IndoData Pipeline

**Automated Indonesian Public Data ETL Pipeline & Mini Data Warehouse**

[![CI](https://github.com/GregoriusStvn/indodata-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/GregoriusStvn/indodata-pipeline/actions/workflows/ci.yml)
[![Daily ETL](https://github.com/GregoriusStvn/indodata-pipeline/actions/workflows/daily_etl.yml/badge.svg)](https://github.com/GregoriusStvn/indodata-pipeline/actions/workflows/daily_etl.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![DuckDB](https://img.shields.io/badge/DuckDB-Analytical_Warehouse-FFF000?style=flat-square&logo=duckdb&logoColor=black)](https://duckdb.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791?style=flat-square&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Analytics_API-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-52525B?style=flat-square)](LICENSE)

</div>

---

## Overview

**IndoData Pipeline** is a production-style data engineering project that automatically extracts live Indonesian public datasets, enforces data quality gates, models them into a **Medallion Architecture (`raw` -> `staging` -> `analytics` Star Schema)**, and exposes the curated warehouse via a **FastAPI REST API**, **Parquet exports**, and an automated **daily Markdown report** ([`reports/DAILY_REPORT.md`](reports/DAILY_REPORT.md)).

### Live Public Data Sources (No API Keys Required)

| Source | Endpoint(s) | Dataset & Purpose |
| :--- | :--- | :--- |
| **BMKG TEWS** | `gempaterkini.json` & `gempadirasakan.json` | Recent M>=5.0 & felt earthquakes across Indonesia, merged & deduplicated by canonical event key |
| **Frankfurter FX** | `api.frankfurter.dev/v1/{range}?base=IDR` | Daily reference IDR exchange rates (`USD`, `EUR`, `SGD`, `JPY`, `MYR`, `AUD`) loaded incrementally |

---

## Architecture

```mermaid
flowchart LR
    A["BMKG TEWS JSON Feeds"] --> B["Python Extractors (httpx + tenacity)"]
    C["Frankfurter Daily FX API"] --> B
    B --> D["Bronze: raw.* (Append / Hash Tracked)"]
    D --> E["Transform & Deduplicate (Pydantic + Decimal)"]
    E --> F["Silver: staging.* (Normalized)"]
    F --> G["Gold: analytics.* (Star Schema + Views)"]
    G --> H{"Data Quality Gate (7 Checks)"}
    H -->|Pass| I["Update Watermarks + Export Parquet"]
    H -->|Fail| J["Abort Run & Log Failure in meta.etl_runs"]
    I --> K["reports/DAILY_REPORT.md + FastAPI /api/v1/*"]
```

### Gold Star Schema ERD

```mermaid
erDiagram
    dim_date ||--o{ fact_earthquakes : "date_key"
    dim_region ||--o{ fact_earthquakes : "region_key"
    dim_date ||--o{ fact_fx_rates : "date_key"
    dim_currency ||--o{ fact_fx_rates : "currency_code"

    dim_date {
        int date_key PK
        date full_date
        int year
        int quarter
        int month
        boolean is_weekend
    }
    dim_region {
        text region_key PK
        text region_name
    }
    dim_currency {
        text currency_code PK
        text currency_name
        text symbol
    }
    fact_earthquakes {
        text event_key PK
        int date_key FK
        text region_key FK
        timestamptz occurred_at_utc
        numeric magnitude
        numeric depth_km
        text depth_category
        text severity_level
        boolean tsunami_potential
        int max_mmi
    }
    fact_fx_rates {
        int date_key PK
        text currency_code PK
        date rate_date
        double rate_from_idr
        numeric idr_per_unit
    }
```

---

## Key Data Engineering Practices Implemented

- **Medallion & Star Schema Separation**: Clean isolation between raw landing (`raw.*`), standardized records (`staging.*`), dimensional models (`analytics.dim_*`, `analytics.fact_*`), and operational observability (`meta.etl_runs`, `meta.watermarks`, `meta.quality_checks`).
- **Idempotent Loads**: Re-running the pipeline for overlapping dates or identical feeds updates/merges without duplicating facts (`ON CONFLICT` across both DuckDB and PostgreSQL).
- **Incremental Watermark with Overlap Window**: Tracks the latest synced date in `meta.watermarks` and re-fetches a 3-day overlap window to safely handle weekends, holidays, and late feed updates.
- **Automated Data Quality Gate**: Blocks completion and flags `meta.etl_runs` as `failed` if any of 7 checks fail (`no_null_earthquake_keys`, `valid_indonesia_bbox`, `valid_magnitude_range`, `valid_depth_positive`, `no_duplicate_earthquakes`, `valid_fx_positive_rates`, `fx_no_extreme_spike`).
- **SQL Window Functions**: `analytics.vw_fx_daily_trends` computes day-over-day percentage change (`LAG`) and 7-day moving average (`AVG OVER ROWS BETWEEN 6 PRECEDING AND CURRENT ROW`).
- **Dual-Engine Warehouse**: Zero-setup **DuckDB** (+ Parquet export) for local & GitHub Actions runs, and **PostgreSQL 16** (`psycopg` v3 + composite indexes + `BIGINT IDENTITY`) for containerized production.

---

## Quick Start

### 1. Local Mode (DuckDB — Zero Setup)

```bash
git clone https://github.com/GregoriusStvn/indodata-pipeline.git
cd indodata-pipeline

python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1

pip install -e ".[dev]"

# Run live ETL pipeline (fetches BMKG + last 14 days of IDR FX rates)
indodata run --backfill-days 14

# Inspect data quality checks or regenerate Markdown report
indodata quality
indodata report

# Start the FastAPI analytics server
indodata serve --host 127.0.0.1 --port 8000
```

### 2. Production Mode (Docker Compose + PostgreSQL 16)

```bash
docker compose up -d postgres
docker compose run --rm pipeline
docker compose up -d api
```

---

## FastAPI Analytics Endpoints

Once running (`http://127.0.0.1:8000/docs` for interactive Swagger UI):

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Warehouse backend status & row counts across layers |
| `GET` | `/api/v1/runs` | Recent ETL run history & quality gate outcomes |
| `GET` | `/api/v1/earthquakes` | Filterable earthquakes (`min_magnitude`, `region`, `depth_category`, `limit`) |
| `GET` | `/api/v1/earthquakes/summary` | Aggregated seismic statistics grouped by region |
| `GET` | `/api/v1/fx/latest` | Latest IDR rates with daily % change and 7-day moving average |
| `GET` | `/api/v1/fx/history/{currency}` | Historical IDR exchange rate trend for a currency (e.g. `USD`, `SGD`) |

---

## Testing & CI

```bash
ruff check src tests
pytest -v
```

- **CI (`.github/workflows/ci.yml`)**: Runs Ruff linting, unit + DuckDB E2E tests, and PostgreSQL 16 service integration tests on every push and pull request.
- **Daily Automation (`.github/workflows/daily_etl.yml`)**: Runs every day at `01:00 UTC` (`08:00 WIB`), executes the live pipeline, and updates [`reports/DAILY_REPORT.md`](reports/DAILY_REPORT.md).
