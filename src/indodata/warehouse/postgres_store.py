"""PostgreSQL implementation of the IndoData Medallion & Star Schema warehouse."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import psycopg
from psycopg.rows import dict_row

from indodata.models import (
    CleanEarthquake,
    CleanFxRate,
    EtlRunSummary,
    QualityCheckResult,
    RawBmkgEarthquake,
    RawFxRate,
)
from indodata.transform.frankfurter import CURRENCY_METADATA
from indodata.warehouse.base import WarehouseStore, build_dim_date_tuple, resolve_sql_path


class PostgresWarehouse(WarehouseStore):
    """Production PostgreSQL analytical warehouse powered by psycopg v3."""

    backend_name = "postgres"

    def __init__(self, database_url: str) -> None:
        self._conn = psycopg.connect(database_url, row_factory=dict_row)

    def close(self) -> None:
        self._conn.close()

    def init_schema(self) -> None:
        ddl_path = resolve_sql_path("postgres/001_init_schema.sql")
        with self._conn.cursor() as cur:
            cur.execute(ddl_path.read_text(encoding="utf-8"))
        self._conn.commit()

    def start_run(self, run_id: str, started_at: datetime) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO meta.etl_runs (run_id, started_at, status, backend)
                VALUES (%s, %s, 'running', %s)
                """,
                (run_id, started_at, self.backend_name),
            )
        self._conn.commit()

    def finish_run(self, summary: EtlRunSummary) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                UPDATE meta.etl_runs
                SET finished_at = %s,
                    status = %s,
                    earthquakes_extracted = %s,
                    earthquakes_loaded = %s,
                    fx_extracted = %s,
                    fx_loaded = %s,
                    quality_passed = %s,
                    error_message = %s
                WHERE run_id = %s
                """,
                (
                    summary.finished_at,
                    summary.status,
                    summary.earthquakes_extracted,
                    summary.earthquakes_loaded,
                    summary.fx_extracted,
                    summary.fx_loaded,
                    summary.quality_passed,
                    summary.error_message,
                    summary.run_id,
                ),
            )
        self._conn.commit()

    def get_watermark(self, source_name: str) -> str | None:
        with self._conn.cursor() as cur:
            cur.execute(
                "SELECT watermark_value FROM meta.watermarks WHERE source_name = %s",
                (source_name,),
            )
            row = cur.fetchone()
        return str(row["watermark_value"]) if row else None

    def set_watermark(
        self, source_name: str, watermark_value: str, updated_at: datetime
    ) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO meta.watermarks (source_name, watermark_value, updated_at)
                VALUES (%s, %s, %s)
                ON CONFLICT (source_name) DO UPDATE SET
                    watermark_value = EXCLUDED.watermark_value,
                    updated_at = EXCLUDED.updated_at
                """,
                (source_name, watermark_value, updated_at),
            )
        self._conn.commit()

    def load_raw_earthquakes(self, records: list[RawBmkgEarthquake]) -> int:
        if not records:
            return 0
        now = datetime.now(UTC)
        params = [
            (
                r.event_key,
                r.source_feed,
                r.occurred_at_utc,
                r.raw_tanggal,
                r.raw_jam,
                r.raw_coordinates,
                r.raw_magnitude,
                r.raw_kedalaman,
                r.raw_wilayah,
                r.raw_potensi,
                r.raw_dirasakan,
                r.payload_hash,
                json.dumps(json.loads(r.payload_json)),
                now,
            )
            for r in records
        ]
        with self._conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO raw.bmkg_earthquakes (
                    event_key, source_feed, occurred_at_utc, raw_tanggal, raw_jam,
                    raw_coordinates, raw_magnitude, raw_kedalaman, raw_wilayah,
                    raw_potensi, raw_dirasakan, payload_hash, payload_json, ingested_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (event_key) DO UPDATE SET
                    raw_potensi = COALESCE(raw.bmkg_earthquakes.raw_potensi, EXCLUDED.raw_potensi),
                    raw_dirasakan = COALESCE(
                        raw.bmkg_earthquakes.raw_dirasakan, EXCLUDED.raw_dirasakan
                    ),
                    payload_hash = EXCLUDED.payload_hash,
                    payload_json = EXCLUDED.payload_json,
                    ingested_at = EXCLUDED.ingested_at
                """,
                params,
            )
        self._conn.commit()
        return len(records)

    def load_raw_fx_rates(self, records: list[RawFxRate]) -> int:
        if not records:
            return 0
        now = datetime.now(UTC)
        params = [
            (
                r.rate_date,
                r.base_currency,
                r.target_currency,
                r.rate_from_base,
                r.payload_hash,
                now,
            )
            for r in records
        ]
        with self._conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO raw.fx_rates (
                    rate_date, base_currency, target_currency,
                    rate_from_base, payload_hash, ingested_at
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (rate_date, base_currency, target_currency) DO UPDATE SET
                    rate_from_base = EXCLUDED.rate_from_base,
                    payload_hash = EXCLUDED.payload_hash,
                    ingested_at = EXCLUDED.ingested_at
                """,
                params,
            )
        self._conn.commit()
        return len(records)

    def _upsert_dim_dates(self, cur: psycopg.Cursor[Any], dates: set[Any]) -> None:
        if not dates:
            return
        rows = [build_dim_date_tuple(d) for d in sorted(dates)]
        cur.executemany(
            """
            INSERT INTO analytics.dim_date (
                date_key, full_date, year, quarter, month,
                month_name, day_of_month, day_of_week, is_weekend
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (date_key) DO NOTHING
            """,
            rows,
        )

    def load_clean_earthquakes(self, records: list[CleanEarthquake]) -> int:
        if not records:
            return 0
        now = datetime.now(UTC)

        with self._conn.cursor() as cur:
            self._upsert_dim_dates(cur, {r.occurred_date_wib for r in records})

            regions = {r.region_key: r.region_name for r in records}
            cur.executemany(
                """
                INSERT INTO analytics.dim_region (region_key, region_name, updated_at)
                VALUES (%s, %s, %s)
                ON CONFLICT (region_key) DO UPDATE SET
                    region_name = EXCLUDED.region_name,
                    updated_at = EXCLUDED.updated_at
                """,
                [(key, name, now) for key, name in regions.items()],
            )

            staging_rows = [
                (
                    r.event_key,
                    r.occurred_at_utc,
                    r.occurred_date_wib,
                    r.latitude,
                    r.longitude,
                    r.magnitude,
                    r.depth_km,
                    r.depth_category,
                    r.severity_level,
                    r.region_name,
                    r.raw_region,
                    r.tsunami_potential,
                    r.felt_report,
                    r.max_mmi,
                    r.source_feeds,
                    now,
                )
                for r in records
            ]
            cur.executemany(
                """
                INSERT INTO staging.earthquakes_clean (
                    event_key, occurred_at_utc, occurred_date_wib, latitude, longitude,
                    magnitude, depth_km, depth_category, severity_level, region_name,
                    raw_region, tsunami_potential, felt_report, max_mmi, source_feeds, updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (event_key) DO UPDATE SET
                    tsunami_potential = staging.earthquakes_clean.tsunami_potential
                        OR EXCLUDED.tsunami_potential,
                    felt_report = COALESCE(
                        EXCLUDED.felt_report, staging.earthquakes_clean.felt_report
                    ),
                    max_mmi = COALESCE(EXCLUDED.max_mmi, staging.earthquakes_clean.max_mmi),
                    source_feeds = EXCLUDED.source_feeds,
                    updated_at = EXCLUDED.updated_at
                """,
                staging_rows,
            )

            fact_rows = [
                (
                    r.event_key,
                    r.date_key,
                    r.region_key,
                    r.occurred_at_utc,
                    r.latitude,
                    r.longitude,
                    r.magnitude,
                    r.depth_km,
                    r.depth_category,
                    r.severity_level,
                    r.tsunami_potential,
                    r.felt_report,
                    r.max_mmi,
                    r.source_feeds,
                    now,
                )
                for r in records
            ]
            cur.executemany(
                """
                INSERT INTO analytics.fact_earthquakes (
                    event_key, date_key, region_key, occurred_at_utc, latitude, longitude,
                    magnitude, depth_km, depth_category, severity_level, tsunami_potential,
                    felt_report, max_mmi, source_feeds, loaded_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (event_key) DO UPDATE SET
                    tsunami_potential = analytics.fact_earthquakes.tsunami_potential
                        OR EXCLUDED.tsunami_potential,
                    felt_report = COALESCE(
                        EXCLUDED.felt_report, analytics.fact_earthquakes.felt_report
                    ),
                    max_mmi = COALESCE(EXCLUDED.max_mmi, analytics.fact_earthquakes.max_mmi),
                    source_feeds = EXCLUDED.source_feeds,
                    loaded_at = EXCLUDED.loaded_at
                """,
                fact_rows,
            )

        self._conn.commit()
        return len(records)

    def load_clean_fx_rates(self, records: list[CleanFxRate]) -> int:
        if not records:
            return 0
        now = datetime.now(UTC)

        with self._conn.cursor() as cur:
            self._upsert_dim_dates(cur, {r.rate_date for r in records})

            currencies = {
                r.target_currency: CURRENCY_METADATA.get(
                    r.target_currency, (r.target_currency, r.target_currency)
                )
                for r in records
            }
            cur.executemany(
                """
                INSERT INTO analytics.dim_currency (currency_code, currency_name, symbol)
                VALUES (%s, %s, %s)
                ON CONFLICT (currency_code) DO NOTHING
                """,
                [(code, name, sym) for code, (name, sym) in currencies.items()],
            )

            staging_rows = [
                (
                    r.rate_date,
                    r.base_currency,
                    r.target_currency,
                    r.rate_from_idr,
                    r.idr_per_unit,
                    now,
                )
                for r in records
            ]
            cur.executemany(
                """
                INSERT INTO staging.fx_rates_clean (
                    rate_date, base_currency, target_currency,
                    rate_from_idr, idr_per_unit, updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (rate_date, base_currency, target_currency) DO UPDATE SET
                    rate_from_idr = EXCLUDED.rate_from_idr,
                    idr_per_unit = EXCLUDED.idr_per_unit,
                    updated_at = EXCLUDED.updated_at
                """,
                staging_rows,
            )

            fact_rows = [
                (
                    r.date_key,
                    r.target_currency,
                    r.rate_date,
                    r.base_currency,
                    r.rate_from_idr,
                    r.idr_per_unit,
                    now,
                )
                for r in records
            ]
            cur.executemany(
                """
                INSERT INTO analytics.fact_fx_rates (
                    date_key, currency_code, rate_date, base_currency,
                    rate_from_idr, idr_per_unit, loaded_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (date_key, currency_code) DO UPDATE SET
                    rate_from_idr = EXCLUDED.rate_from_idr,
                    idr_per_unit = EXCLUDED.idr_per_unit,
                    loaded_at = EXCLUDED.loaded_at
                """,
                fact_rows,
            )

        self._conn.commit()
        return len(records)

    def save_quality_checks(self, checks: list[QualityCheckResult]) -> None:
        if not checks:
            return
        with self._conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO meta.quality_checks (
                    check_id, run_id, check_name, dataset, passed,
                    failed_count, details, checked_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (check_id) DO UPDATE SET
                    passed = EXCLUDED.passed,
                    failed_count = EXCLUDED.failed_count,
                    details = EXCLUDED.details,
                    checked_at = EXCLUDED.checked_at
                """,
                [
                    (
                        c.check_id,
                        c.run_id,
                        c.check_name,
                        c.dataset,
                        c.passed,
                        c.failed_count,
                        c.details,
                        c.checked_at,
                    )
                    for c in checks
                ],
            )
        self._conn.commit()

    def _fetch_dicts(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._conn.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())

    def get_all_clean_earthquakes(self) -> list[CleanEarthquake]:
        rows = self._fetch_dicts(
            """
            SELECT
                f.event_key, f.date_key, f.occurred_at_utc,
                s.occurred_date_wib, f.latitude, f.longitude,
                f.magnitude, f.depth_km, f.depth_category, f.severity_level,
                f.region_key, r.region_name, s.raw_region,
                f.tsunami_potential, f.felt_report, f.max_mmi, f.source_feeds
            FROM analytics.fact_earthquakes f
            JOIN analytics.dim_region r ON r.region_key = f.region_key
            JOIN staging.earthquakes_clean s ON s.event_key = f.event_key
            ORDER BY f.occurred_at_utc DESC
            """
        )
        return [CleanEarthquake(**row) for row in rows]

    def get_all_clean_fx_rates(self) -> list[CleanFxRate]:
        rows = self._fetch_dicts(
            """
            SELECT
                date_key, rate_date, base_currency,
                currency_code AS target_currency,
                rate_from_idr, idr_per_unit
            FROM analytics.fact_fx_rates
            ORDER BY rate_date DESC, currency_code ASC
            """
        )
        return [CleanFxRate(**row) for row in rows]

    def get_recent_runs(self, limit: int = 10) -> list[dict[str, Any]]:
        return self._fetch_dicts(
            """
            SELECT *
            FROM meta.etl_runs
            ORDER BY started_at DESC
            LIMIT %s
            """,
            (limit,),
        )

    def get_latest_quality_checks(
        self, run_id: str | None = None
    ) -> list[dict[str, Any]]:
        if run_id:
            return self._fetch_dicts(
                """
                SELECT check_id, run_id, check_name, dataset, passed,
                       failed_count, details, checked_at
                FROM meta.quality_checks
                WHERE run_id = %s
                ORDER BY check_name
                """,
                (run_id,),
            )
        return self._fetch_dicts(
            """
            SELECT q.check_id, q.run_id, q.check_name, q.dataset, q.passed,
                   q.failed_count, q.details, q.checked_at
            FROM meta.quality_checks q
            WHERE q.run_id = (
                SELECT run_id FROM meta.etl_runs ORDER BY started_at DESC LIMIT 1
            )
            ORDER BY q.check_name
            """
        )

    def query_earthquakes(
        self,
        min_magnitude: float | None = None,
        region: str | None = None,
        depth_category: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        clauses = ["1 = 1"]
        params: list[Any] = []
        if min_magnitude is not None:
            clauses.append("f.magnitude >= %s")
            params.append(Decimal(str(min_magnitude)))
        if region:
            clauses.append("LOWER(r.region_name) LIKE %s")
            params.append(f"%{region.strip().lower()}%")
        if depth_category:
            clauses.append("f.depth_category = %s")
            params.append(depth_category.strip().lower())
        params.append(limit)
        where_sql = " AND ".join(clauses)
        return self._fetch_dicts(
            f"""
            SELECT
                f.event_key,
                f.occurred_at_utc,
                r.region_name,
                f.latitude,
                f.longitude,
                f.magnitude,
                f.depth_km,
                f.depth_category,
                f.severity_level,
                f.tsunami_potential,
                f.felt_report,
                f.max_mmi,
                f.source_feeds
            FROM analytics.fact_earthquakes f
            JOIN analytics.dim_region r ON r.region_key = f.region_key
            WHERE {where_sql}
            ORDER BY f.occurred_at_utc DESC
            LIMIT %s
            """,
            tuple(params),
        )

    def get_earthquake_region_summary(self, limit: int = 25) -> list[dict[str, Any]]:
        return self._fetch_dicts(
            """
            SELECT *
            FROM analytics.vw_earthquake_region_summary
            ORDER BY total_events DESC, max_magnitude DESC
            LIMIT %s
            """,
            (limit,),
        )

    def get_latest_fx_trends(self) -> list[dict[str, Any]]:
        return self._fetch_dicts(
            """
            SELECT *
            FROM analytics.vw_fx_daily_trends
            WHERE rate_date = (SELECT MAX(rate_date) FROM analytics.fact_fx_rates)
            ORDER BY currency_code ASC
            """
        )

    def get_fx_history(
        self, currency_code: str, limit: int = 30
    ) -> list[dict[str, Any]]:
        return self._fetch_dicts(
            """
            SELECT *
            FROM analytics.vw_fx_daily_trends
            WHERE currency_code = %s
            ORDER BY rate_date DESC
            LIMIT %s
            """,
            (currency_code.strip().upper(), limit),
        )

    def get_warehouse_counts(self) -> dict[str, int]:
        tables = {
            "raw_earthquakes": "raw.bmkg_earthquakes",
            "raw_fx_rates": "raw.fx_rates",
            "fact_earthquakes": "analytics.fact_earthquakes",
            "fact_fx_rates": "analytics.fact_fx_rates",
            "dim_regions": "analytics.dim_region",
            "dim_dates": "analytics.dim_date",
        }
        counts: dict[str, int] = {}
        with self._conn.cursor() as cur:
            for label, table_name in tables.items():
                cur.execute(f"SELECT COUNT(*) AS cnt FROM {table_name}")
                row = cur.fetchone()
                counts[label] = int(row["cnt"]) if row else 0
        return counts
