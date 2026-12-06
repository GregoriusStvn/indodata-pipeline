-- IndoData Pipeline — DuckDB Medallion & Star Schema DDL

CREATE SCHEMA IF NOT EXISTS meta;
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS analytics;

-- ============================================================
-- META LAYER (Pipeline Observability, Watermarks & Quality)
-- ============================================================

CREATE TABLE IF NOT EXISTS meta.etl_runs (
    run_id TEXT PRIMARY KEY,
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ,
    status TEXT NOT NULL,
    backend TEXT NOT NULL,
    earthquakes_extracted INTEGER NOT NULL DEFAULT 0,
    earthquakes_loaded INTEGER NOT NULL DEFAULT 0,
    fx_extracted INTEGER NOT NULL DEFAULT 0,
    fx_loaded INTEGER NOT NULL DEFAULT 0,
    quality_passed BOOLEAN,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS meta.watermarks (
    source_name TEXT PRIMARY KEY,
    watermark_value TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS meta.quality_checks (
    check_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    check_name TEXT NOT NULL,
    dataset TEXT NOT NULL,
    passed BOOLEAN NOT NULL,
    failed_count INTEGER NOT NULL DEFAULT 0,
    details TEXT NOT NULL,
    checked_at TIMESTAMPTZ NOT NULL
);

-- ============================================================
-- RAW LAYER / BRONZE (Idempotent Source Landing)
-- ============================================================

CREATE TABLE IF NOT EXISTS raw.bmkg_earthquakes (
    event_key TEXT PRIMARY KEY,
    source_feed TEXT NOT NULL,
    occurred_at_utc TIMESTAMPTZ NOT NULL,
    raw_tanggal TEXT NOT NULL,
    raw_jam TEXT NOT NULL,
    raw_coordinates TEXT NOT NULL,
    raw_magnitude TEXT NOT NULL,
    raw_kedalaman TEXT NOT NULL,
    raw_wilayah TEXT NOT NULL,
    raw_potensi TEXT,
    raw_dirasakan TEXT,
    payload_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS raw.fx_rates (
    rate_date DATE NOT NULL,
    base_currency TEXT NOT NULL,
    target_currency TEXT NOT NULL,
    rate_from_base DOUBLE NOT NULL,
    payload_hash TEXT NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (rate_date, base_currency, target_currency)
);

-- ============================================================
-- STAGING LAYER / SILVER (Cleaned, Standardized, Deduplicated)
-- ============================================================

CREATE TABLE IF NOT EXISTS staging.earthquakes_clean (
    event_key TEXT PRIMARY KEY,
    occurred_at_utc TIMESTAMPTZ NOT NULL,
    occurred_date_wib DATE NOT NULL,
    latitude NUMERIC(8, 4) NOT NULL,
    longitude NUMERIC(8, 4) NOT NULL,
    magnitude NUMERIC(4, 2) NOT NULL,
    depth_km NUMERIC(7, 2) NOT NULL,
    depth_category TEXT NOT NULL,
    severity_level TEXT NOT NULL,
    region_name TEXT NOT NULL,
    raw_region TEXT NOT NULL,
    tsunami_potential BOOLEAN NOT NULL,
    felt_report TEXT,
    max_mmi INTEGER,
    source_feeds TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS staging.fx_rates_clean (
    rate_date DATE NOT NULL,
    base_currency TEXT NOT NULL,
    target_currency TEXT NOT NULL,
    rate_from_idr DOUBLE NOT NULL,
    idr_per_unit NUMERIC(16, 4) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (rate_date, base_currency, target_currency)
);

-- ============================================================
-- ANALYTICS LAYER / GOLD (Star Schema Dimensions & Facts)
-- Note: Foreign key constraints are omitted on DuckDB fact tables
-- to allow safe idempotent ON CONFLICT upserts on dimensions.
-- ============================================================

CREATE TABLE IF NOT EXISTS analytics.dim_date (
    date_key INTEGER PRIMARY KEY,
    full_date DATE NOT NULL UNIQUE,
    year INTEGER NOT NULL,
    quarter INTEGER NOT NULL,
    month INTEGER NOT NULL,
    month_name TEXT NOT NULL,
    day_of_month INTEGER NOT NULL,
    day_of_week INTEGER NOT NULL,
    is_weekend BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics.dim_region (
    region_key TEXT PRIMARY KEY,
    region_name TEXT NOT NULL UNIQUE,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics.dim_currency (
    currency_code TEXT PRIMARY KEY,
    currency_name TEXT NOT NULL,
    symbol TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics.fact_earthquakes (
    event_key TEXT PRIMARY KEY,
    date_key INTEGER NOT NULL,
    region_key TEXT NOT NULL,
    occurred_at_utc TIMESTAMPTZ NOT NULL,
    latitude NUMERIC(8, 4) NOT NULL,
    longitude NUMERIC(8, 4) NOT NULL,
    magnitude NUMERIC(4, 2) NOT NULL,
    depth_km NUMERIC(7, 2) NOT NULL,
    depth_category TEXT NOT NULL,
    severity_level TEXT NOT NULL,
    tsunami_potential BOOLEAN NOT NULL,
    felt_report TEXT,
    max_mmi INTEGER,
    source_feeds TEXT NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics.fact_fx_rates (
    date_key INTEGER NOT NULL,
    currency_code TEXT NOT NULL,
    rate_date DATE NOT NULL,
    base_currency TEXT NOT NULL,
    rate_from_idr DOUBLE NOT NULL,
    idr_per_unit NUMERIC(16, 4) NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (date_key, currency_code)
);

-- ============================================================
-- ANALYTICAL VIEWS (Window Functions & Aggregations)
-- ============================================================

CREATE OR REPLACE VIEW analytics.vw_fx_daily_trends AS
WITH lagged AS (
    SELECT
        f.rate_date,
        f.currency_code,
        c.currency_name,
        c.symbol,
        f.idr_per_unit,
        LAG(f.idr_per_unit) OVER (
            PARTITION BY f.currency_code
            ORDER BY f.rate_date
        ) AS prev_day_idr,
        ROUND(
            AVG(f.idr_per_unit) OVER (
                PARTITION BY f.currency_code
                ORDER BY f.rate_date
                ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
            ),
            4
        ) AS ma_7d_idr
    FROM analytics.fact_fx_rates f
    JOIN analytics.dim_currency c
        ON c.currency_code = f.currency_code
)
SELECT
    rate_date,
    currency_code,
    currency_name,
    symbol,
    idr_per_unit,
    prev_day_idr,
    CASE
        WHEN prev_day_idr IS NULL OR prev_day_idr = 0 THEN NULL
        ELSE ROUND(((idr_per_unit - prev_day_idr) / prev_day_idr) * 100.0, 4)
    END AS daily_change_pct,
    ma_7d_idr
FROM lagged;

CREATE OR REPLACE VIEW analytics.vw_earthquake_region_summary AS
SELECT
    r.region_key,
    r.region_name,
    COUNT(*) AS total_events,
    ROUND(AVG(f.magnitude), 2) AS avg_magnitude,
    MAX(f.magnitude) AS max_magnitude,
    ROUND(AVG(f.depth_km), 2) AS avg_depth_km,
    SUM(CASE WHEN f.depth_category = 'shallow' THEN 1 ELSE 0 END) AS shallow_events,
    SUM(CASE WHEN f.tsunami_potential THEN 1 ELSE 0 END) AS tsunami_alert_events,
    MAX(f.occurred_at_utc) AS latest_event_utc
FROM analytics.fact_earthquakes f
JOIN analytics.dim_region r
    ON r.region_key = f.region_key
GROUP BY r.region_key, r.region_name;
