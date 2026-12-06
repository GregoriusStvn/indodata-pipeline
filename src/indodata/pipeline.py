"""End-to-end ETL pipeline orchestration."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from indodata.config import Settings
from indodata.extract.bmkg import BmkgExtractor
from indodata.extract.frankfurter import FrankfurterExtractor
from indodata.models import EtlRunSummary
from indodata.quality.checks import DataQualityError, evaluate_quality_checks
from indodata.report.generator import generate_daily_report
from indodata.transform.bmkg import transform_bmkg_records
from indodata.transform.frankfurter import transform_fx_records
from indodata.warehouse.base import WarehouseStore, create_warehouse


class IndoDataPipeline:
    """Coordinates Extract -> Bronze -> Silver/Gold -> Quality -> Report."""

    def __init__(
        self,
        settings: Settings,
        warehouse: WarehouseStore | None = None,
        bmkg_extractor: BmkgExtractor | None = None,
        fx_extractor: FrankfurterExtractor | None = None,
    ) -> None:
        self._settings = settings
        self._owns_warehouse = warehouse is None
        self._warehouse = warehouse or create_warehouse(settings)
        self._bmkg_extractor = bmkg_extractor or BmkgExtractor(settings.http_timeout_seconds)
        self._fx_extractor = fx_extractor or FrankfurterExtractor(
            settings.http_timeout_seconds, settings.fx_symbols
        )

    def _resolve_fx_window(self, backfill_days: int | None) -> tuple[date, date]:
        today_utc = datetime.now(UTC).date()
        if backfill_days is not None:
            return today_utc - timedelta(days=backfill_days), today_utc

        watermark = self._warehouse.get_watermark("frankfurter_fx")
        if watermark:
            # 3-day overlap window safely bridges weekends/holidays and revisions
            return date.fromisoformat(watermark) - timedelta(days=3), today_utc

        return today_utc - timedelta(days=self._settings.fx_backfill_days), today_utc

    def run(self, backfill_days: int | None = None) -> EtlRunSummary:
        """Execute a full idempotent ETL run with quality gating."""
        started_at = datetime.now(UTC)
        run_id = f"run_{started_at.strftime('%Y%m%dT%H%M%SZ')}_{uuid4().hex[:6]}"

        self._warehouse.init_schema()
        self._warehouse.start_run(run_id, started_at)

        summary = EtlRunSummary(
            run_id=run_id,
            started_at=started_at,
            status="running",
            backend=self._warehouse.backend_name,
        )

        try:
            fx_start, fx_end = self._resolve_fx_window(backfill_days)

            raw_earthquakes = self._bmkg_extractor.extract()
            raw_fx_rates = self._fx_extractor.extract(fx_start, fx_end)
            summary.earthquakes_extracted = len(raw_earthquakes)
            summary.fx_extracted = len(raw_fx_rates)

            self._warehouse.load_raw_earthquakes(raw_earthquakes)
            self._warehouse.load_raw_fx_rates(raw_fx_rates)

            clean_earthquakes = transform_bmkg_records(raw_earthquakes)
            clean_fx_rates = transform_fx_records(raw_fx_rates)

            summary.earthquakes_loaded = self._warehouse.load_clean_earthquakes(clean_earthquakes)
            summary.fx_loaded = self._warehouse.load_clean_fx_rates(clean_fx_rates)

            # Evaluate quality checks across all warehouse clean records
            all_earthquakes = self._warehouse.get_all_clean_earthquakes()
            all_fx_rates = self._warehouse.get_all_clean_fx_rates()
            checks = evaluate_quality_checks(run_id, all_earthquakes, all_fx_rates)
            self._warehouse.save_quality_checks(checks)

            failed = [c for c in checks if not c.passed]
            if failed:
                summary.quality_passed = False
                summary.status = "failed"
                summary.finished_at = datetime.now(UTC)
                summary.error_message = (
                    "Data quality gate failed: "
                    + ", ".join(f"{c.check_name}({c.failed_count})" for c in failed)
                )
                self._warehouse.finish_run(summary)
                raise DataQualityError(summary.error_message)

            now_utc = datetime.now(UTC)
            if clean_earthquakes:
                latest_eq = max(eq.occurred_at_utc for eq in clean_earthquakes)
                self._warehouse.set_watermark(
                    "bmkg_earthquakes", latest_eq.isoformat(), now_utc
                )
            if clean_fx_rates:
                latest_fx = max(fx.rate_date for fx in clean_fx_rates)
                self._warehouse.set_watermark("frankfurter_fx", latest_fx.isoformat(), now_utc)

            self._warehouse.export_parquet(self._settings.export_dir)

            summary.quality_passed = True
            summary.status = "success"
            summary.finished_at = datetime.now(UTC)
            self._warehouse.finish_run(summary)

            generate_daily_report(self._warehouse, self._settings.report_path)
            return summary

        except DataQualityError:
            raise
        except Exception as exc:
            summary.status = "failed"
            summary.finished_at = datetime.now(UTC)
            summary.error_message = str(exc)
            self._warehouse.finish_run(summary)
            raise
        finally:
            if self._owns_warehouse:
                self._warehouse.close()
