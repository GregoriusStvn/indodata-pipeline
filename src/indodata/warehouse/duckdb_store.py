"""DuckDB implementation of the IndoData Medallion & Star Schema warehouse."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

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


class DuckDBWarehouse(WarehouseStore):
    """Local file-backed DuckDB analytical warehouse with Parquet export."""

    backend_name = "duckdb"

    def __init__(self, db_path: Path) -> None:
        self._db_path = Path(db_path)
        if str(self._db_path) != ":memory:":
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = duckdb.connect(str(self._db_path))

    def close(self) -> None:
        self._conn.close()

    def init_schema(self) -> None:
        ddl_path = resolve_sql_path("duckdb/001_init_schema.sql")
        self._conn.execute(ddl_path.read_text(encoding="utf-8"))

    def start_run(self, run_id: str, started_at: datetime) -> None:
        self._conn.execute(
            """
            INSERT INTO meta.etl_runs (run_id, started_at, status, backend)
            VALUES (?, ?, 'running', ?)
            """,
            [run_id, started_at, self.backend_name],
        )

    def finish_run(self, summary: EtlRunSummary) -> None:
        self._conn.execute(
            """
            UPDATE meta.etl_runs
            SET finished_at = ?,
                status = ?,
                earthquakes_extracted = ?,
                earthquakes_loaded = ?,
                fx_extracted = ?,
                fx_loaded = ?,
                quality_passed = ?,
                error_message = ?
            WHERE run_id = ?
            """,
            [
                summary.finished_at,
                summary.status,
                summary.earthquakes_extracted,
                summary.earthquakes_loaded,
                summary.fx_extracted,
                summary.fx_loaded,
                summary.quality_passed,
                summary.error_message,
                summary.run_id,
            ],
        )

    def get_watermark(self, source_name: str) -> str | None:
        row = self._conn.execute(
            "SELECT watermark_value FROM meta.watermarks WHERE source_name = ?",
            [source_name],
        ).fetchone()
        return str(row[0]) if row else None

    def set_watermark(
        self, source_name: str, watermark_value: str, updated_at: datetime
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO meta.watermarks (source_name, watermark_value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT (source_name) DO UPDATE SET
                watermark_value = EXCLUDED.watermark_value,
                updated_at = EXCLUDED.updated_at
            """,
            [source_name, watermark_value, updated_at],
        )

    def load_raw_earthquakes(self, records: list[RawBmkgEarthquake]) -> int:
        if not records:
            return 0
        now = datetime.now(UTC)
        params = [
            [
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
                r.payload_json,
                now,
            ]
            for r in records
        ]
        self._conn.executemany(
            """
            INSERT INTO raw.bmkg_earthquakes (
                event_key, source_feed, occurred_at_utc, raw_tanggal, raw_jam,
                raw_coordinates, raw_magnitude, raw_kedalaman, raw_wilayah,
                raw_potensi, raw_dirasakan, payload_hash, payload_json, ingested_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
        return len(records)

    def load_raw_fx_rates(self, records: list[RawFxRate]) -> int:
        if not records:
            return 0
        now = datetime.now(UTC)
        params = [
            [
                r.rate_date,
                r.base_currency,
                r.target_currency,
                r.rate_from_base,
                r.payload_hash,
                now,
            ]
            for r in records
        ]
        self._conn.executemany(
            """
            INSERT INTO raw.fx_rates (
                rate_date, base_currency, target_currency,
                rate_from_base, payload_hash, ingested_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (rate_date, base_currency, target_currency) DO UPDATE SET
                rate_from_base = EXCLUDED.rate_from_base,
                payload_hash = EXCLUDED.payload_hash,
                ingested_at = EXCLUDED.ingested_at
            """,
            params,
        )
        return len(records)

    def _upsert_dim_dates(self, dates: set[Any]) -> None:
        if not dates:
            return
        rows = [list(build_dim_date_tuple(d)) for d in sorted(dates)]
        self._conn.executemany(
            """
            INSERT INTO analytics.dim_date (
                date_key, full_date, year, quarter, month,
                month_name, day_of_month, day_of_week, is_weekend
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (date_key) DO NOTHING
            """,
            rows,
        )

    def load_clean_earthquakes(self, records: list[CleanEarthquake]) -> int:
        if not records:
            return 0
        now = datetime.now(UTC)

        self._upsert_dim_dates({r.occurred_date_wib for r in records})

        regions = {r.region_key: r.region_name for r in records}
        self._conn.executemany(
            """
            INSERT INTO analytics.dim_region (region_key, region_name, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT (region_key) DO NOTHING
            """,
            [[key, name, now] for key, name in regions.items()],
        )

        staging_rows = [
            [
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
            ]
            for r in records
        ]
        self._conn.executemany(
            """
            INSERT INTO staging.earthquakes_clean (
                event_key, occurred_at_utc, occurred_date_wib, latitude, longitude,
                magnitude, depth_km, depth_category, severity_level, region_name,
                raw_region, tsunami_potential, felt_report, max_mmi, source_feeds, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (event_key) DO UPDATE SET
                tsunami_potential = staging.earthquakes_clean.tsunami_potential
                    OR EXCLUDED.tsunami_potential,
                felt_report = COALESCE(EXCLUDED.felt_report, staging.earthquakes_clean.felt_report),
                max_mmi = COALESCE(EXCLUDED.max_mmi, staging.earthquakes_clean.max_mmi),
                source_feeds = EXCLUDED.source_feeds,
                updated_at = EXCLUDED.updated_at
            """,
            staging_rows,
        )

        fact_rows = [
            [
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
            ]
            for r in records
        ]
        self._conn.executemany(
            """
            INSERT INTO analytics.fact_earthquakes (
                event_key, date_key, region_key, occurred_at_utc, latitude, longitude,
                magnitude, depth_km, depth_category, severity_level, tsunami_potential,
                felt_report, max_mmi, source_feeds, loaded_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
        return len(records)

    def load_clean_fx_rates(self, records: list[CleanFxRate]) -> int:
        if not records:
            return 0
        now = datetime.now(UTC)

        self._upsert_dim_dates({r.rate_date for r in records})

        currencies = {
            r.target_currency: CURRENCY_METADATA.get(
                r.target_currency, (r.target_currency, r.target_currency)
            )
            for r in records
        }
        self._conn.executemany(
            """
            INSERT INTO analytics.dim_currency (currency_code, currency_name, symbol)
            VALUES (?, ?, ?)
            ON CONFLICT (currency_code) DO NOTHING
            """,
            [[code, name, sym] for code, (name, sym) in currencies.items()],
        )

        staging_rows = [
            [
                r.rate_date,
                r.base_currency,
                r.target_currency,
                r.rate_from_idr,
                r.idr_per_unit,
                now,
            ]
            for r in records
        ]
        self._conn.executemany(
            """
            INSERT INTO staging.fx_rates_clean (
                rate_date, base_currency, target_currency,
                rate_from_idr, idr_per_unit, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (rate_date, base_currency, target_currency) DO UPDATE SET
                rate_from_idr = EXCLUDED.rate_from_idr,
                idr_per_unit = EXCLUDED.idr_per_unit,
                updated_at = EXCLUDED.updated_at
            """,
            staging_rows,
        )

        fact_rows = [
            [
                r.date_key,
                r.target_currency,
                r.rate_date,
                r.base_currency,
                r.rate_from_idr,
                r.idr_per_unit,
                now,
            ]
            for r in records
        ]
        self._conn.executemany(
            """
            INSERT INTO analytics.fact_fx_rates (
                date_key, currency_code, rate_date, base_currency,
                rate_from_idr, idr_per_unit, loaded_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (date_key, currency_code) DO UPDATE SET
                rate_from_idr = EXCLUDED.rate_from_idr,
                idr_per_unit = EXCLUDED.idr_per_unit,
                loaded_at = EXCLUDED.loaded_at
            """,
            fact_rows,
        )
        return len(records)

    def save_quality_checks(self, checks: list[QualityCheckResult]) -> None:
        if not checks:
            return
        self._conn.executemany(
            """
            INSERT INTO meta.quality_checks (
                check_id, run_id, check_name, dataset, passed,
                failed_count, details, checked_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (check_id) DO UPDATE SET
                passed = EXCLUDED.passed,
                failed_count = EXCLUDED.failed_count,
                details = EXCLUDED.details,
                checked_at = EXCLUDED.checked_at
            """,
            [
                [
                    c.check_id,
                    c.run_id,
                    c.check_name,
                    c.dataset,
                    c.passed,
                    c.failed_count,
                    c.details,
                    c.checked_at,
                ]
                for c in checks
            ],
        )

    def _fetch_dicts(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        cursor = self._conn.execute(sql, params or [])
        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]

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
            LIMIT ?
            """,
            [limit],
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
                WHERE run_id = ?
                ORDER BY check_name
                """,
                [run_id],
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
            clauses.append("f.magnitude >= ?")
            params.append(Decimal(str(min_magnitude)))
        if region:
            clauses.append("LOWER(r.region_name) LIKE ?")
            params.append(f"%{region.strip().lower()}%")
        if depth_category:
            clauses.append("f.depth_category = ?")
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
            LIMIT ?
            """,
            params,
        )

    def get_earthquake_region_summary(self, limit: int = 25) -> list[dict[str, Any]]:
        return self._fetch_dicts(
            """
            SELECT *
            FROM analytics.vw_earthquake_region_summary
            ORDER BY total_events DESC, max_magnitude DESC
            LIMIT ?
            """,
            [limit],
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
            WHERE currency_code = ?
            ORDER BY rate_date DESC
            LIMIT ?
            """,
            [currency_code.strip().upper(), limit],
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
        for label, table_name in tables.items():
            row = self._conn.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()
            counts[label] = int(row[0]) if row else 0
        return counts

    def export_parquet(self, export_dir: Path) -> list[Path]:
        export_dir.mkdir(parents=True, exist_ok=True)
        exports = {
            "fact_earthquakes.parquet": "analytics.fact_earthquakes",
            "fact_fx_rates.parquet": "analytics.fact_fx_rates",
        }
        written: list[Path] = []
        for filename, table_name in exports.items():
            target = export_dir / filename
            escaped = str(target.resolve()).replace("'", "''")
            self._conn.execute(f"COPY {table_name} TO '{escaped}' (FORMAT PARQUET)")
            written.append(target)
        return written
