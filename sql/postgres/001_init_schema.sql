-- IndoData Pipeline — PostgreSQL Medallion & Star Schema DDL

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
    status TEXT NOT NULL CHECK (status IN ('running', 'success', 'failed')),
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
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    check_id TEXT NOT NULL UNIQUE,
    run_id TEXT NOT NULL REFERENCES meta.etl_runs (run_id) ON DELETE CASCADE,
    check_name TEXT NOT NULL,
    dataset TEXT NOT NULL,
    passed BOOLEAN NOT NULL,
    failed_count INTEGER NOT NULL DEFAULT 0,
    details TEXT NOT NULL,
    checked_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_quality_checks_run_id
    ON meta.quality_checks (run_id);

-- ============================================================
-- RAW LAYER / BRONZE (Idempotent Source Landing)
-- ============================================================

CREATE TABLE IF NOT EXISTS raw.bmkg_earthquakes (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_key TEXT NOT NULL UNIQUE,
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
    payload_json JSONB NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS raw.fx_rates (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    rate_date DATE NOT NULL,
    base_currency TEXT NOT NULL,
    target_currency TEXT NOT NULL,
    rate_from_base DOUBLE PRECISION NOT NULL CHECK (rate_from_base > 0),
    payload_hash TEXT NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT uq_raw_fx_rates UNIQUE (rate_date, base_currency, target_currency)
);

-- ============================================================
-- STAGING LAYER / SILVER (Cleaned, Standardized, Deduplicated)
-- ============================================================

CREATE TABLE IF NOT EXISTS staging.earthquakes_clean (
    event_key TEXT PRIMARY KEY,
    occurred_at_utc TIMESTAMPTZ NOT NULL,
    occurred_date_wib DATE NOT NULL,
    latitude NUMERIC(8, 4) NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude NUMERIC(8, 4) NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    magnitude NUMERIC(4, 2) NOT NULL CHECK (magnitude > 0 AND magnitude <= 10),
    depth_km NUMERIC(7, 2) NOT NULL CHECK (depth_km >= 0),
    depth_category TEXT NOT NULL CHECK (depth_category IN ('shallow', 'intermediate', 'deep')),
    severity_level TEXT NOT NULL CHECK (severity_level IN ('minor', 'light', 'moderate', 'strong', 'major')),
    region_name TEXT NOT NULL,
    raw_region TEXT NOT NULL,
    tsunami_potential BOOLEAN NOT NULL,
    felt_report TEXT,
    max_mmi INTEGER CHECK (max_mmi IS NULL OR (max_mmi BETWEEN 1 AND 12)),
    source_feeds TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS staging.fx_rates_clean (
    rate_date DATE NOT NULL,
    base_currency TEXT NOT NULL,
    target_currency TEXT NOT NULL,
    rate_from_idr DOUBLE PRECISION NOT NULL CHECK (rate_from_idr > 0),
    idr_per_unit NUMERIC(16, 4) NOT NULL CHECK (idr_per_unit > 0),
    updated_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (rate_date, base_currency, target_currency)
);

-- ============================================================
-- ANALYTICS LAYER / GOLD (Star Schema Dimensions & Facts)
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
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_key TEXT NOT NULL UNIQUE,
    date_key INTEGER NOT NULL REFERENCES analytics.dim_date (date_key),
    region_key TEXT NOT NULL REFERENCES analytics.dim_region (region_key),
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

CREATE INDEX IF NOT EXISTS idx_fact_earthquakes_region_time
    ON analytics.fact_earthquakes (region_key, occurred_at_utc DESC);

CREATE INDEX IF NOT EXISTS idx_fact_earthquakes_mag
    ON analytics.fact_earthquakes (magnitude DESC, occurred_at_utc DESC);

CREATE TABLE IF NOT EXISTS analytics.fact_fx_rates (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date_key INTEGER NOT NULL REFERENCES analytics.dim_date (date_key),
    currency_code TEXT NOT NULL REFERENCES analytics.dim_currency (currency_code),
    rate_date DATE NOT NULL,
    base_currency TEXT NOT NULL,
    rate_from_idr DOUBLE PRECISION NOT NULL,
    idr_per_unit NUMERIC(16, 4) NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT uq_fact_fx_rates UNIQUE (date_key, currency_code)
);

CREATE INDEX IF NOT EXISTS idx_fact_fx_currency_date
    ON analytics.fact_fx_rates (currency_code, rate_date DESC);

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
    COUNT(*)::INTEGER AS total_events,
    ROUND(AVG(f.magnitude), 2) AS avg_magnitude,
    MAX(f.magnitude) AS max_magnitude,
    ROUND(AVG(f.depth_km), 2) AS avg_depth_km,
    SUM(CASE WHEN f.depth_category = 'shallow' THEN 1 ELSE 0 END)::INTEGER AS shallow_events,
    SUM(CASE WHEN f.tsunami_potential THEN 1 ELSE 0 END)::INTEGER AS tsunami_alert_events,
    MAX(f.occurred_at_utc) AS latest_event_utc
FROM analytics.fact_earthquakes f
JOIN analytics.dim_region r
    ON r.region_key = f.region_key
GROUP BY r.region_key, r.region_name;
